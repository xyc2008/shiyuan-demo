from __future__ import annotations

import re
from dataclasses import dataclass

from ..config import get_settings
from .llm import LlmParseError, parse_with_llm

INTEREST_KEYWORDS: dict[str, tuple[str, ...]] = {
    "gardening": (
        "养花", "种花", "浇花", "盆栽", "绿植", "多肉", "植物", "花卉", "花盆", "花园",
        "月季", "茉莉", "绿萝", "吊兰", "发财树", "君子兰", "栀子", "长寿花", "仙人掌",
        "文竹", "薄荷", "绣球", "玫瑰", "花",
    ),
    "calligraphy": ("书法", "写字", "毛笔", "练字", "硬笔", "楷书", "行书"),
    "painting": ("画画", "绘画", "国画", "水彩", "素描", "油画", "涂色"),
    "photography": ("摄影", "拍照", "相机", "拍摄", "拍照片"),
    "music": ("乐器", "唱歌", "钢琴", "吉他", "二胡", "口琴", "电子琴", "唱一首"),
    "reading": ("读书", "阅读", "看书", "小说", "读一本"),
    "cooking": ("做菜", "烘焙", "炒菜", "煮饭", "面点", "做一道", "下厨"),
    "handcraft": ("手工", "编织", "剪纸", "钩针", "毛线", "折纸"),
}

PLANT_NAMES = (
    "茉莉", "绿萝", "多肉", "月季", "吊兰", "发财树", "君子兰", "栀子", "长寿花",
    "仙人掌", "文竹", "薄荷", "绣球", "玫瑰", "茶花", "太阳花",
)

GOAL_BY_INTEREST = {
    "gardening": "学会养好一盆花",
    "calligraphy": "学会写毛笔字",
    "painting": "学会画一幅小画",
    "photography": "学会拍一张好照片",
    "music": "学会唱一首歌",
    "reading": "读完一本书",
    "cooking": "学会做一道家常菜",
    "handcraft": "学会做一件小手工",
    "other": "完成一个小愿望",
}

_EXPERIENCE_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("advanced", ("很多年", "几十年", "多年", "老手", "专家", "一直都很会")),
    (
        "beginner",
        (
            "没养过", "没种过", "从没", "从来没有", "第一次", "新手", "零基础",
            "不会养", "养不活", "养死了", "养死过", "总是死", "没经验", "不太会",
        ),
    ),
    ("intermediate", ("养过", "养了", "种过", "有经验", "会养", "养得不错", "一直在养")),
)

_NO_BALCONY = ("没有阳台", "没阳台", "无阳台", "没有露台", "没露台", "没有窗台", "没窗台", "室内", "客厅", "卧室", "屋里")
_HAS_BALCONY = ("阳台", "露台", "窗台", "院子", "天台", "飘窗", "朝南")

_MINUTES_RE = re.compile(r"(\d{1,3})\s*(?:分钟|分)")
_MINUTES_WORDS: tuple[tuple[str, int], ...] = (
    ("半小时", 30),
    ("半个小时", 30),
    ("一刻钟", 15),
    ("一个钟头", 60),
    ("一小时", 60),
    ("半天", 120),
)

CLARIFICATION_QUESTIONS: dict[str, dict] = {
    "experience": {
        "question_text": "您以前养过花吗？",
        "options": [
            {"value": "beginner", "label": "没养过"},
            {"value": "intermediate", "label": "养过几盆"},
            {"value": "advanced", "label": "养得挺好"},
        ],
    },
    "has_balcony": {
        "question_text": "您家有能晒到太阳的阳台或窗台吗？",
        "options": [
            {"value": "true", "label": "有，能晒到太阳"},
            {"value": "false", "label": "没有"},
            {"value": "unknown", "label": "说不清"},
        ],
    },
    "daily_minutes": {
        "question_text": "您一次大概能花多少分钟来弄花？",
        "options": [
            {"value": "10", "label": "10 分钟"},
            {"value": "15", "label": "15 分钟"},
            {"value": "30", "label": "30 分钟"},
        ],
    },
}

_CLARIFY_ORDER = ("experience", "has_balcony", "daily_minutes")

_GENERIC_QUESTIONS: dict[str, str] = {
    "experience": "您以前做过类似的事吗？",
    "has_balcony": "您家里有方便动手的地方吗？",
    "daily_minutes": "您一次大概能花多少分钟？",
}

_GENERIC_OPTION_LABELS: dict[str, dict[str, str]] = {
    "experience": {"beginner": "没做过", "intermediate": "做过几次", "advanced": "做得挺熟"},
    "has_balcony": {"true": "有", "false": "没有", "unknown": "说不清"},
}


def clarification_question(field_name: str, interest: str | None = None) -> dict:
    base = CLARIFICATION_QUESTIONS[field_name]
    if interest == "gardening":
        return {
            "question_text": base["question_text"],
            "options": [dict(option) for option in base["options"]],
        }
    labels = _GENERIC_OPTION_LABELS.get(field_name, {})
    return {
        "question_text": _GENERIC_QUESTIONS[field_name],
        "options": [
            {"value": option["value"], "label": labels.get(option["value"], option["label"])}
            for option in base["options"]
        ],
    }


@dataclass
class ParsedWish:
    goal: str
    interest: str
    experience: str | None
    has_balcony: bool | None
    daily_minutes: int | None
    parser: str
    error_code: str | None = None


def detect_interest(text: str) -> str:
    best = "other"
    best_hits = 0
    for interest, words in INTEREST_KEYWORDS.items():
        hits = sum(1 for word in words if word in text)
        if hits > best_hits:
            best, best_hits = interest, hits
    return best


def detect_experience(text: str) -> str | None:
    for level, words in _EXPERIENCE_KEYWORDS:
        if any(word in text for word in words):
            return level
    return None


def detect_has_balcony(text: str) -> bool | None:
    if any(word in text for word in _NO_BALCONY):
        return False
    if any(word in text for word in _HAS_BALCONY):
        return True
    return None


def detect_daily_minutes(text: str) -> int | None:
    match = _MINUTES_RE.search(text)
    if match:
        return max(1, min(600, int(match.group(1))))
    for word, minutes in _MINUTES_WORDS:
        if word in text:
            return minutes
    return None


def build_goal(text: str, interest: str) -> str:
    if interest == "gardening":
        for plant in PLANT_NAMES:
            if plant in text:
                return f"学会养好{plant}"
    return GOAL_BY_INTEREST.get(interest, GOAL_BY_INTEREST["other"])


def parse_by_rules(text: str) -> ParsedWish:
    cleaned = text.strip()
    interest = detect_interest(cleaned)
    return ParsedWish(
        goal=build_goal(cleaned, interest),
        interest=interest,
        experience=detect_experience(cleaned),
        has_balcony=detect_has_balcony(cleaned),
        daily_minutes=detect_daily_minutes(cleaned),
        parser="rules",
    )


def parse_wish(text: str) -> ParsedWish:
    settings = get_settings()
    if settings.llm_enabled and settings.llm_api_key:
        try:
            out = parse_with_llm(text)
            return ParsedWish(
                goal=out.goal,
                interest=out.interest,
                experience=out.experience,
                has_balcony=out.has_balcony,
                daily_minutes=out.daily_minutes,
                parser="llm",
            )
        except LlmParseError as exc:
            fallback = parse_by_rules(text)
            fallback.error_code = exc.code
            return fallback
    return parse_by_rules(text)


def next_clarification_field(
    *, experience: str | None, has_balcony: bool | None, daily_minutes: int | None
) -> str | None:
    filled = {"experience": experience, "has_balcony": has_balcony, "daily_minutes": daily_minutes}
    for field_name in _CLARIFY_ORDER:
        if filled[field_name] is None:
            return field_name
    return None


def parse_clarification_value(field_name: str, value: str):
    if field_name == "experience":
        allowed = {option["value"] for option in CLARIFICATION_QUESTIONS["experience"]["options"]}
        if value not in allowed:
            raise ValueError(value)
        return value
    if field_name == "has_balcony":
        if value not in {"true", "false", "unknown"}:
            raise ValueError(value)
        return {"true": True, "false": False, "unknown": None}[value]
    if field_name == "daily_minutes":
        minutes = int(value)
        if not 1 <= minutes <= 600:
            raise ValueError(value)
        return minutes
    raise ValueError(field_name)


def clarification_label(field_name: str, value: str | None, interest: str | None = None) -> str | None:
    if value is None:
        return None
    for option in clarification_question(field_name, interest)["options"]:
        if option["value"] == value:
            return option["label"]
    return None
