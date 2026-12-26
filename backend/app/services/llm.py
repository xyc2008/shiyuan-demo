from __future__ import annotations

import json
import re
from typing import Any, Literal

import httpx
from pydantic import BaseModel, ValidationError, field_validator

from ..config import get_settings
from ..models import INTERESTS

SYSTEM_PROMPT = """你是「拾愿」App 的愿望解析助手，服务对象是老年人。
请把用户的口语愿望整理成一个 JSON 对象，只输出 JSON，不要解释：
{
  "goal": "一句话目标，如 学会养护茉莉",
  "interest": "从 gardening, calligraphy, painting, music, reading, photography, cooking, handcraft, other 中选一个",
  "experience": "beginner | intermediate | advanced | null",
  "has_balcony": "true | false | null，用户是否提到有阳台或窗台",
  "daily_minutes": "整数分钟 | null，用户每天/每次能花的分钟数"
}
没提到的字段一律填 null，不要猜测。"""

_FENCE_RE = re.compile(r"^```(?:json)?\s*|\s*```$", re.IGNORECASE)
_RETRY_STATUSES = (429, 500, 502, 503, 504)
_CACHE_LIMIT = 256
_cache: dict[tuple[str, str, str], "LlmWishOut"] = {}


def clear_llm_cache() -> None:
    _cache.clear()


class LlmParseError(Exception):
    def __init__(self, code: str) -> None:
        super().__init__(code)
        self.code = code


class LlmWishOut(BaseModel):
    goal: str
    interest: str
    experience: Literal["beginner", "intermediate", "advanced"] | None = None
    has_balcony: bool | None = None
    daily_minutes: int | None = None

    @field_validator("interest")
    @classmethod
    def _known_interest(cls, value: str) -> str:
        return value if value in INTERESTS else "other"

    @field_validator("daily_minutes")
    @classmethod
    def _sane_minutes(cls, value: int | None) -> int | None:
        if value is None:
            return None
        return max(1, min(600, int(value)))

    @field_validator("goal")
    @classmethod
    def _short_goal(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("goal is empty")
        return value[:120]


def _strip_fence(content: str) -> str:
    return _FENCE_RE.sub("", content.strip()).strip()


def parse_with_llm(text: str, *, transport: httpx.BaseTransport | None = None) -> LlmWishOut:
    settings = get_settings()
    if not settings.llm_api_key:
        raise LlmParseError("LLM_NOT_CONFIGURED")

    cache_key = (settings.prompt_version, settings.llm_model, text)
    if transport is None and cache_key in _cache:
        return _cache[cache_key]

    payload: dict[str, Any] = {
        "model": settings.llm_model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
    }
    headers = {"Authorization": f"Bearer {settings.llm_api_key}"}
    url = settings.llm_base_url.rstrip("/") + "/chat/completions"
    retries = max(0, settings.llm_max_retries)

    response: httpx.Response | None = None
    for attempt in range(retries + 1):
        try:
            with httpx.Client(timeout=settings.llm_timeout_seconds, transport=transport) as client:
                response = client.post(url, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            if attempt < retries:
                continue
            raise LlmParseError("LLM_UNREACHABLE") from exc

        if response.status_code != 200:
            if response.status_code in _RETRY_STATUSES and attempt < retries:
                continue
            raise LlmParseError(f"LLM_HTTP_{response.status_code}")
        break
    if response is None:
        raise LlmParseError("LLM_UNREACHABLE")

    try:
        content = response.json()["choices"][0]["message"]["content"]
    except (ValueError, KeyError, IndexError, TypeError) as exc:
        raise LlmParseError("LLM_BAD_RESPONSE") from exc

    try:
        data = json.loads(_strip_fence(content))
    except (ValueError, TypeError) as exc:
        raise LlmParseError("LLM_BAD_JSON") from exc

    try:
        out = LlmWishOut.model_validate(data)
    except ValidationError as exc:
        raise LlmParseError("LLM_BAD_SCHEMA") from exc

    if transport is None:
        if len(_cache) >= _CACHE_LIMIT:
            _cache.pop(next(iter(_cache)))
        _cache[cache_key] = out
    return out
