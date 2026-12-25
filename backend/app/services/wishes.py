from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..errors import ApiError
from ..models import User, Wish, WishClarification, new_id, utcnow
from .matching import build_recommendations
from .wish_parser import (
    clarification_label,
    clarification_question,
    next_clarification_field,
    parse_clarification_value,
    parse_wish,
)


def owned_wish(db: Session, user: User, wish_id: str) -> Wish:
    wish = db.get(Wish, wish_id)
    if wish is None or wish.user_id != user.id:
        raise ApiError(404, "WISH_NOT_FOUND", "没有找到这个愿望")
    return wish


def _pending_clarification(db: Session, wish: Wish) -> WishClarification | None:
    clarification = db.scalar(select(WishClarification).where(WishClarification.wish_id == wish.id))
    if clarification is None or clarification.answered_at is not None:
        return None
    return clarification


def wish_payload(db: Session, wish: Wish) -> dict:
    clarification = _pending_clarification(db, wish)
    return {
        "wish_id": wish.id,
        "status": wish.status,
        "raw_text": wish.raw_text,
        "goal": wish.goal,
        "interest": wish.interest,
        "experience": wish.experience,
        "constraints": dict(wish.constraints_json or {}),
        "clarification": (
            {
                "id": clarification.id,
                "field_name": clarification.field_name,
                "question_text": clarification.question_text,
                "options": list(clarification.options_json or []),
            }
            if clarification
            else None
        ),
        "prompt_version": wish.prompt_version,
        "last_error_code": wish.last_error_code,
        "created_at": wish.created_at,
    }


def create_wish(db: Session, user: User, payload) -> dict:
    if payload.client_request_id:
        existing = db.scalar(
            select(Wish).where(
                Wish.user_id == user.id, Wish.client_request_id == payload.client_request_id
            )
        )
        if existing is not None:
            return wish_payload(db, existing)

    parsed = parse_wish(payload.content)
    wish = Wish(
        user_id=user.id,
        raw_text=payload.content,
        input_mode=payload.input_mode,
        status="RECEIVED",
        goal=parsed.goal,
        interest=parsed.interest,
        experience=parsed.experience,
        constraints_json={"has_balcony": parsed.has_balcony, "daily_minutes": parsed.daily_minutes},
        preset_id=payload.preset_id,
        parse_attempts=1,
        prompt_version=get_settings().prompt_version,
        last_error_code=parsed.error_code,
        client_request_id=payload.client_request_id or new_id(),
    )
    db.add(wish)
    db.flush()

    field_name = next_clarification_field(
        experience=parsed.experience,
        has_balcony=parsed.has_balcony,
        daily_minutes=parsed.daily_minutes,
    )
    if field_name is not None:
        question = clarification_question(field_name, wish.interest)
        db.add(
            WishClarification(
                wish_id=wish.id,
                field_name=field_name,
                question_text=question["question_text"],
                options_json=list(question["options"]),
                skipped=0,
            )
        )
        wish.status = "NEEDS_CLARIFICATION"
    else:
        wish.status = "STRUCTURED"
        wish.structured_at = utcnow()

    db.commit()
    return wish_payload(db, wish)


def answer_clarification(db: Session, user: User, wish_id: str, payload) -> dict:
    wish = owned_wish(db, user, wish_id)
    clarification = _pending_clarification(db, wish)
    if clarification is None:
        if wish.status == "NEEDS_CLARIFICATION":
            raise ApiError(409, "NO_PENDING_CLARIFICATION", "这个问题已经不需要回答了")
        return wish_payload(db, wish)

    if payload.skipped or payload.selected_value is None:
        clarification.skipped = 1
        clarification.selected_label = "说不清"
    else:
        try:
            value = parse_clarification_value(clarification.field_name, payload.selected_value)
        except (ValueError, TypeError):
            raise ApiError(422, "INVALID_OPTION", "这个选项不对，请重新选一下")

        clarification.selected_value = payload.selected_value
        clarification.selected_label = clarification_label(
            clarification.field_name, payload.selected_value, wish.interest
        )
        if clarification.field_name == "experience":
            wish.experience = value
        elif clarification.field_name == "has_balcony":
            wish.constraints_json = {**(wish.constraints_json or {}), "has_balcony": value}
        elif clarification.field_name == "daily_minutes":
            wish.constraints_json = {**(wish.constraints_json or {}), "daily_minutes": value}

    clarification.answered_at = utcnow()
    wish.clarification_count = wish.clarification_count + 1
    wish.status = "STRUCTURED"
    wish.structured_at = utcnow()
    db.commit()
    return wish_payload(db, wish)


def get_recommendations(db: Session, user: User, wish_id: str) -> dict:
    wish = owned_wish(db, user, wish_id)
    if wish.status == "NEEDS_CLARIFICATION":
        raise ApiError(409, "CLARIFICATION_REQUIRED", "还需要您回答一个问题")
    return build_recommendations(db, wish)
