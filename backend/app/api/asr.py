from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile

from ..deps import get_current_user
from ..errors import ApiError
from ..models import User

router = APIRouter(prefix="/api/v1/asr", tags=["asr"])


@router.post("/transcriptions")
async def transcribe(
    file: UploadFile | None = File(default=None),
    _user: User = Depends(get_current_user),
) -> dict:
    raise ApiError(503, "ASR_NOT_CONFIGURED", "语音转文字还没开通，请先打字告诉我们")
