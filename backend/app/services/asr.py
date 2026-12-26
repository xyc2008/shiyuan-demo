from __future__ import annotations

import struct
from dataclasses import dataclass

import httpx

from ..config import Settings, get_settings

ASR_PRESETS: dict[str, dict[str, str]] = {
    "siliconflow": {"base_url": "https://api.siliconflow.cn/v1", "model": "FunAudioLLM/SenseVoiceSmall"},
    "openai": {"base_url": "https://api.openai.com/v1", "model": "whisper-1"},
    "dashscope": {"base_url": "https://dashscope.aliyuncs.com/compatible-mode/v1", "model": "qwen3-asr-flash"},
    "local": {"base_url": "http://127.0.0.1:8000/v1", "model": "whisper-1"},
    "custom": {"base_url": "", "model": ""},
}
CLOUD_PROVIDERS = ("siliconflow", "openai", "dashscope")
PROVIDER_ALIASES = {"custom": "custom", "disabled": "disabled", **{k: k for k in ASR_PRESETS}}


class AsrNotConfigured(Exception):
    pass


class AsrEmptyTranscript(Exception):
    pass


class AsrProviderError(Exception):
    def __init__(self, code: str, *, retryable: bool = False) -> None:
        super().__init__(code)
        self.code = code
        self.retryable = retryable


@dataclass
class AsrResult:
    text: str
    provider: str
    model: str


def active_provider(settings: Settings) -> str:
    if not settings.asr_enabled:
        return "disabled"
    provider = settings.asr_provider.strip().lower()
    if provider in FAILING_PROVIDERS:
        return "disabled"
    return provider


FAILING_PROVIDERS = ("", "disabled", "none", "off")


def _resolved(settings: Settings) -> tuple[str, str, str]:
    provider = settings.asr_provider.strip().lower()
    preset = ASR_PRESETS.get(provider, {})
    base_url = (settings.asr_base_url or preset.get("base_url", "")).strip().rstrip("/")
    model = (settings.asr_model or preset.get("model", "")).strip()
    return provider, base_url, model


def asr_configured(settings: Settings | None = None) -> bool:
    settings = settings or get_settings()
    provider = active_provider(settings)
    if provider == "disabled":
        return False
    _, base_url, model = _resolved(settings)
    if not base_url or not model:
        return False
    if provider in CLOUD_PROVIDERS or provider not in ASR_PRESETS:
        return bool(settings.asr_api_key)
    return True


def sniff_audio(data: bytes) -> tuple[str, str] | None:
    """按文件头识别音频格式，返回 (mime, 扩展名)。不认识返回 None。"""
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "audio/wav", "wav"
    if len(data) >= 12 and data[4:8] == b"ftyp":
        brand = data[8:12]
        if brand.startswith(b"3g"):
            return "audio/3gpp", "3gp"
        return "audio/mp4", "m4a"
    if data[:4] == b"OggS":
        return "audio/ogg", "ogg"
    if data[:5] == b"#!AMR":
        return "audio/amr", "amr"
    if data[:4] == b"\x1a\x45\xdf\xa3":
        return "audio/webm", "webm"
    if data[:3] == b"ID3" or (len(data) >= 2 and data[0] == 0xFF and data[1] in (0xFB, 0xF3, 0xF2)):
        return "audio/mpeg", "mp3"
    return None


def parse_wav_duration_ms(data: bytes) -> int | None:
    """解析 WAV 头部的 fmt/data 块计算时长；不是合法 WAV 返回 None。"""
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        return None
    offset = 12
    byte_rate = 0
    data_size = 0
    while offset + 8 <= len(data):
        chunk_id = data[offset : offset + 4]
        (chunk_size,) = struct.unpack("<I", data[offset + 4 : offset + 8])
        body = offset + 8
        if chunk_id == b"fmt " and body + 16 <= len(data):
            byte_rate = struct.unpack("<I", data[body + 8 : body + 12])[0]
        elif chunk_id == b"data":
            data_size = min(chunk_size, len(data) - body)
            break
        offset = body + chunk_size + (chunk_size & 1)
    if byte_rate <= 0 or data_size <= 0:
        return None
    return int(data_size * 1000 / byte_rate)


def transcribe(
    audio_bytes: bytes,
    *,
    filename: str,
    mime: str,
    transport: httpx.BaseTransport | None = None,
) -> AsrResult:
    settings = get_settings()
    if not asr_configured(settings):
        raise AsrNotConfigured

    provider, base_url, model = _resolved(settings)
    url = base_url + "/audio/transcriptions"
    headers = {"Authorization": f"Bearer {settings.asr_api_key}"} if settings.asr_api_key else {}
    data = {"model": model, "language": settings.asr_language, "response_format": "json"}
    retries = max(0, settings.asr_max_retries)
    last_error: AsrProviderError | None = None

    for attempt in range(retries + 1):
        try:
            with httpx.Client(timeout=settings.asr_timeout_seconds, transport=transport) as client:
                response = client.post(
                    url,
                    data=data,
                    files={"file": (filename, audio_bytes, mime)},
                    headers=headers,
                )
        except httpx.TimeoutException as exc:
            last_error = AsrProviderError("ASR_TIMEOUT", retryable=True)
            if attempt < retries:
                continue
            raise last_error from exc
        except httpx.HTTPError as exc:
            last_error = AsrProviderError("ASR_UNREACHABLE", retryable=True)
            if attempt < retries:
                continue
            raise last_error from exc

        if response.status_code in (429, 500, 502, 503, 504):
            last_error = AsrProviderError(f"ASR_HTTP_{response.status_code}", retryable=True)
            if attempt < retries:
                continue
            raise last_error
        if response.status_code != 200:
            raise AsrProviderError(f"ASR_HTTP_{response.status_code}", retryable=False)

        try:
            body = response.json()
        except ValueError as exc:
            raise AsrProviderError("ASR_BAD_RESPONSE", retryable=False) from exc
        if not isinstance(body, dict) or not isinstance(body.get("text"), str):
            raise AsrProviderError("ASR_BAD_RESPONSE", retryable=False)
        text = body["text"].strip()
        if not text:
            raise AsrEmptyTranscript
        return AsrResult(text=text, provider=provider, model=model)

    raise last_error or AsrProviderError("ASR_FAILED", retryable=False)
