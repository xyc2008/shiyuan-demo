from fastapi import APIRouter

from ..config import get_settings
from ..services import asr as asr_service

router = APIRouter(tags=["health"])


@router.get("/healthz")
def healthz() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "features": {
            "asr": asr_service.asr_configured(settings),
            "llm": bool(settings.llm_enabled and settings.llm_api_key),
            "admin": bool(settings.admin_token),
        },
    }
