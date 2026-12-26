from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile
from starlette.concurrency import run_in_threadpool

from ..deps import get_current_user
from ..errors import ApiError
from ..models import User
from ..schemas import TranscriptionResponse
from ..services import asr as asr_service

router = APIRouter(prefix="/api/v1/asr", tags=["asr"])


@router.post("/transcriptions", response_model=TranscriptionResponse)
async def transcribe(
    file: UploadFile | None = File(default=None),
    _user: User = Depends(get_current_user),
) -> TranscriptionResponse:
    settings = asr_service.get_settings()
    if not asr_service.asr_configured(settings):
        raise ApiError(503, "ASR_NOT_CONFIGURED", "语音转文字还没开通，请先打字告诉我们")

    if file is None:
        raise ApiError(422, "ASR_EMPTY_FILE", "没有收到声音，请再说一次")
    audio = await file.read()
    if not audio:
        raise ApiError(422, "ASR_EMPTY_FILE", "没有收到声音，请再说一次")
    if len(audio) > settings.asr_max_bytes:
        raise ApiError(413, "ASR_FILE_TOO_LARGE", "这段录音太长啦，请说短一点")

    sniffed = asr_service.sniff_audio(audio)
    if sniffed is None:
        raise ApiError(422, "ASR_UNSUPPORTED_FORMAT", "这个录音格式暂时听不了，请再说一次")
    mime, ext = sniffed

    if ext == "wav":
        duration_ms = asr_service.parse_wav_duration_ms(audio)
        if duration_ms is not None and duration_ms > settings.asr_max_seconds * 1000:
            raise ApiError(
                422, "ASR_AUDIO_TOO_LONG", f"一次最多说 {settings.asr_max_seconds} 秒，请分几次说"
            )

    try:
        result = await run_in_threadpool(
            asr_service.transcribe, audio, filename=f"voice.{ext}", mime=mime
        )
    except asr_service.AsrNotConfigured as exc:
        raise ApiError(503, "ASR_NOT_CONFIGURED", "语音转文字还没开通，请先打字告诉我们") from exc
    except asr_service.AsrEmptyTranscript as exc:
        raise ApiError(422, "ASR_EMPTY_TRANSCRIPT", "没听清，请再说一次") from exc
    except asr_service.AsrProviderError as exc:
        raise ApiError(502, "ASR_FAILED", "没听清，请再说一次") from exc

    return TranscriptionResponse(text=result.text, provider=result.provider, model=result.model)
