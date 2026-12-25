from __future__ import annotations

import httpx
import pytest

from app.config import Settings
from app.services.difficulty import evaluate, score_attempt
from app.services.wish_parser import (
    build_goal,
    detect_daily_minutes,
    detect_experience,
    detect_has_balcony,
    detect_interest,
    next_clarification_field,
    parse_by_rules,
    parse_clarification_value,
)


def test_parse_full_sentence():
    parsed = parse_by_rules("我想在阳台养一盆茉莉，每天能有30分钟，以前没养过")
    assert parsed.interest == "gardening"
    assert parsed.goal == "学会养好茉莉"
    assert parsed.experience == "beginner"
    assert parsed.has_balcony is True
    assert parsed.daily_minutes == 30
    assert parsed.parser == "rules"
    assert parsed.error_code is None


def test_parse_indoor_and_word_minutes():
    parsed = parse_by_rules("我在客厅养绿萝，一次半小时")
    assert parsed.interest == "gardening"
    assert parsed.goal == "学会养好绿萝"
    assert parsed.has_balcony is False
    assert parsed.daily_minutes == 30
    assert parsed.experience is None


def test_parse_other_interests():
    assert detect_interest("我想学书法") == "calligraphy"
    assert build_goal("我想学书法", "calligraphy") == "学会写毛笔字"
    assert detect_interest("今天天气不错") == "other"
    assert build_goal("今天天气不错", "other") == "完成一个小愿望"


def test_detectors():
    assert detect_experience("我养了很多年月季") == "advanced"
    assert detect_experience("我养过几盆") == "intermediate"
    assert detect_experience("从来没种过") == "beginner"
    assert detect_experience("想试试看") is None
    assert detect_has_balcony("窗台朝南") is True
    assert detect_has_balcony("没有阳台") is False
    assert detect_has_balcony("放在桌上") is None
    assert detect_daily_minutes("一刻钟") == 15
    assert detect_daily_minutes("每天 45 分钟") == 45
    assert detect_daily_minutes("随便多久") is None


def test_clarification_order_and_values():
    assert next_clarification_field(experience=None, has_balcony=True, daily_minutes=10) == "experience"
    assert next_clarification_field(experience="beginner", has_balcony=None, daily_minutes=10) == "has_balcony"
    assert next_clarification_field(experience="beginner", has_balcony=True, daily_minutes=None) == "daily_minutes"
    assert next_clarification_field(experience="beginner", has_balcony=True, daily_minutes=10) is None
    assert parse_clarification_value("experience", "beginner") == "beginner"
    assert parse_clarification_value("has_balcony", "true") is True
    assert parse_clarification_value("has_balcony", "unknown") is None
    assert parse_clarification_value("daily_minutes", "15") == 15
    with pytest.raises(ValueError):
        parse_clarification_value("has_balcony", "也许")
    with pytest.raises(ValueError):
        parse_clarification_value("daily_minutes", "9999")


def test_score_help_only_is_below_threshold():
    score, parts = score_attempt(help_count=1)
    assert score == 1
    assert parts["HELP_THRESHOLD"] == 1
    assert evaluate(help_count=1) is None


def test_two_helps_reach_help_threshold():
    score, parts = score_attempt(help_count=2)
    assert score == 2
    assert parts["HELP_THRESHOLD"] == 2
    suggestion = evaluate(help_count=2)
    assert suggestion is not None
    assert suggestion.trigger_type == "HELP_THRESHOLD"
    assert suggestion.score == 2
    assert score_attempt(help_count=5)[1]["HELP_THRESHOLD"] == 2


def test_score_self_too_hard():
    suggestion = evaluate(self_rating="TOO_HARD")
    assert suggestion is not None
    assert suggestion.trigger_type == "SELF_TOO_HARD"
    assert suggestion.score == 2


def test_score_incomplete_streak():
    assert evaluate(consecutive_incomplete_count=1) is None
    suggestion = evaluate(consecutive_incomplete_count=2)
    assert suggestion is not None
    assert suggestion.trigger_type == "INCOMPLETE_STREAK"
    assert suggestion.score == 2


def test_priority_and_accumulation():
    suggestion = evaluate(consecutive_incomplete_count=2, help_count=1, self_rating="TOO_HARD")
    assert suggestion is not None
    assert suggestion.score == 5
    assert suggestion.trigger_type == "SELF_TOO_HARD"
    only_help_and_streak = evaluate(consecutive_incomplete_count=2, help_count=1)
    assert only_help_and_streak is not None
    assert only_help_and_streak.score == 3
    assert only_help_and_streak.trigger_type == "INCOMPLETE_STREAK"
    assert evaluate(self_rating="JUST_RIGHT") is None


def test_llm_success_with_fence(monkeypatch):
    from app.services import llm as llm_module

    monkeypatch.setattr(
        llm_module,
        "get_settings",
        lambda: Settings(llm_enabled=True, llm_api_key="test-key", llm_base_url="https://llm.test/v1"),
    )
    captured = {}

    def handler(request: httpx.Request) -> httpx.Response:
        captured["url"] = str(request.url)
        captured["auth"] = request.headers.get("authorization")
        captured["body"] = request.read().decode("utf-8")
        content = '```json\n{"goal": "学会养护茉莉", "interest": "gardening", "experience": "beginner",'
        content += ' "has_balcony": true, "daily_minutes": 20}\n```'
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    out = llm_module.parse_with_llm("我想养茉莉", transport=httpx.MockTransport(handler))
    assert out.goal == "学会养护茉莉"
    assert out.interest == "gardening"
    assert out.experience == "beginner"
    assert out.has_balcony is True
    assert out.daily_minutes == 20
    assert captured["url"] == "https://llm.test/v1/chat/completions"
    assert captured["auth"] == "Bearer test-key"
    assert "response_format" in captured["body"]


def test_llm_not_configured(monkeypatch):
    from app.services import llm as llm_module

    monkeypatch.setattr(llm_module, "get_settings", lambda: Settings(llm_enabled=True, llm_api_key=""))
    with pytest.raises(llm_module.LlmParseError) as exc:
        llm_module.parse_with_llm("我想养花")
    assert exc.value.code == "LLM_NOT_CONFIGURED"


def test_llm_error_codes(monkeypatch):
    from app.services import llm as llm_module

    monkeypatch.setattr(
        llm_module,
        "get_settings",
        lambda: Settings(llm_enabled=True, llm_api_key="test-key", llm_base_url="https://llm.test/v1"),
    )

    def respond(content: str, status: int = 200) -> httpx.MockTransport:
        def handler(_request: httpx.Request) -> httpx.Response:
            if status != 200:
                return httpx.Response(status, json={"error": "boom"})
            return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

        return httpx.MockTransport(handler)

    cases = [
        (respond("", 500), "LLM_HTTP_500"),
        (respond("这不是 JSON"), "LLM_BAD_JSON"),
        (respond('{"interest": "gardening"}'), "LLM_BAD_SCHEMA"),
    ]
    for transport, expected in cases:
        with pytest.raises(llm_module.LlmParseError) as exc:
            llm_module.parse_with_llm("我想养花", transport=transport)
        assert exc.value.code == expected

    def broken(_request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("no route")

    with pytest.raises(llm_module.LlmParseError) as exc:
        llm_module.parse_with_llm("我想养花", transport=httpx.MockTransport(broken))
    assert exc.value.code == "LLM_UNREACHABLE"

    def no_choices(_request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"data": []})

    with pytest.raises(llm_module.LlmParseError) as exc:
        llm_module.parse_with_llm("我想养花", transport=httpx.MockTransport(no_choices))
    assert exc.value.code == "LLM_BAD_RESPONSE"


def test_llm_unknown_interest_falls_back_to_other(monkeypatch):
    from app.services import llm as llm_module

    monkeypatch.setattr(
        llm_module,
        "get_settings",
        lambda: Settings(llm_enabled=True, llm_api_key="test-key", llm_base_url="https://llm.test/v1"),
    )

    def handler(_request: httpx.Request) -> httpx.Response:
        content = '{"goal": "学会吹口哨", "interest": "whistling", "experience": null,'
        content += ' "has_balcony": null, "daily_minutes": 9999}'
        return httpx.Response(200, json={"choices": [{"message": {"content": content}}]})

    out = llm_module.parse_with_llm("我想学吹口哨", transport=httpx.MockTransport(handler))
    assert out.interest == "other"
    assert out.daily_minutes == 600


def test_parse_wish_uses_llm_when_enabled(monkeypatch):
    from app.services import wish_parser
    from app.services.llm import LlmWishOut

    monkeypatch.setattr(
        wish_parser,
        "get_settings",
        lambda: Settings(llm_enabled=True, llm_api_key="test-key"),
    )
    monkeypatch.setattr(
        wish_parser,
        "parse_with_llm",
        lambda text: LlmWishOut(goal="学会养好茉莉", interest="gardening", experience="beginner"),
    )
    parsed = wish_parser.parse_wish("随便说点啥")
    assert parsed.parser == "llm"
    assert parsed.goal == "学会养好茉莉"
    assert parsed.experience == "beginner"
    assert parsed.has_balcony is None
    assert parsed.error_code is None


def test_parse_wish_falls_back_to_rules_with_error_code(monkeypatch):
    from app.services import wish_parser
    from app.services.llm import LlmParseError

    monkeypatch.setattr(
        wish_parser,
        "get_settings",
        lambda: Settings(llm_enabled=True, llm_api_key="test-key"),
    )

    def boom(_text: str):
        raise LlmParseError("LLM_UNREACHABLE")

    monkeypatch.setattr(wish_parser, "parse_with_llm", boom)
    parsed = wish_parser.parse_wish("我想在阳台养一盆茉莉，每天能有30分钟，以前没养过")
    assert parsed.parser == "rules"
    assert parsed.error_code == "LLM_UNREACHABLE"
    assert parsed.interest == "gardening"
    assert parsed.goal == "学会养好茉莉"
    assert parsed.experience == "beginner"
    assert parsed.has_balcony is True
    assert parsed.daily_minutes == 30


def test_parse_wish_rules_when_llm_disabled(monkeypatch):
    from app.services import wish_parser

    monkeypatch.setattr(wish_parser, "get_settings", lambda: Settings(llm_enabled=False, llm_api_key=""))
    parsed = wish_parser.parse_wish("我想养一盆多肉，每天10分钟")
    assert parsed.parser == "rules"
    assert parsed.error_code is None
    assert parsed.goal == "学会养好多肉"
