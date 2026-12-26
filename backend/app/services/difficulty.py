from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import get_settings
from ..models import DifficultyAdjustment, PlanItem, Task, TaskAttempt, TaskVariant

TRIGGER_PRIORITY = ("SELF_TOO_HARD", "INCOMPLETE_STREAK", "HELP_THRESHOLD")


@dataclass
class Suggestion:
    trigger_type: str
    score: int


def score_attempt(
    *, consecutive_incomplete_count: int = 0, help_count: int = 0, self_rating: str | None = None
) -> tuple[int, dict[str, int]]:
    settings = get_settings()
    parts = {
        "SELF_TOO_HARD": settings.difficulty_self_too_hard_score if self_rating == "TOO_HARD" else 0,
        "INCOMPLETE_STREAK": (
            settings.difficulty_incomplete_streak_score
            if consecutive_incomplete_count >= settings.difficulty_incomplete_streak_trigger
            else 0
        ),
        "HELP_THRESHOLD": settings.difficulty_help_score
        * min(max(help_count, 0), settings.difficulty_help_trigger),
    }
    return sum(parts.values()), parts


def evaluate(
    *, consecutive_incomplete_count: int = 0, help_count: int = 0, self_rating: str | None = None
) -> Suggestion | None:
    score, parts = score_attempt(
        consecutive_incomplete_count=consecutive_incomplete_count,
        help_count=help_count,
        self_rating=self_rating,
    )
    if score < get_settings().difficulty_threshold_score:
        return None
    for trigger in TRIGGER_PRIORITY:
        if parts[trigger] > 0:
            return Suggestion(trigger_type=trigger, score=score)
    return None


def pending_adjustment(db: Session, plan_item_id: str) -> DifficultyAdjustment | None:
    return db.scalar(
        select(DifficultyAdjustment)
        .where(
            DifficultyAdjustment.plan_item_id == plan_item_id,
            DifficultyAdjustment.decision == "PENDING",
        )
        .order_by(DifficultyAdjustment.created_at.desc())
        .limit(1)
    )


def _explanation_for(db: Session, task_id: str, variant_cursor: int) -> str | None:
    variants = list(
        db.scalars(select(TaskVariant).where(TaskVariant.task_id == task_id).order_by(TaskVariant.variant_no))
    )
    if not variants:
        return None
    wanted = variant_cursor + 1
    chosen = next((v for v in variants if v.variant_no == wanted), None)
    if chosen is None:
        chosen = next((v for v in variants if v.is_primary), variants[0])
    return chosen.explanation_text


def next_variant_cursor(db: Session, task_id: str, variant_cursor: int) -> int | None:
    """variant_cursor 从 0 开始，展示第 cursor+1 种讲法；返回下一个能换到的游标。"""
    wanted_no = variant_cursor + 2
    for variant in db.scalars(
        select(TaskVariant).where(TaskVariant.task_id == task_id).order_by(TaskVariant.variant_no)
    ):
        if variant.variant_no >= wanted_no:
            return variant.variant_no - 1
    return None


def create_adjustment(
    db: Session, attempt: TaskAttempt, item: PlanItem, suggestion: Suggestion
) -> DifficultyAdjustment:
    from_task = db.get(Task, item.current_task_id)
    to_task_id = from_task.easier_task_id if from_task else None
    variant_before = item.variant_cursor
    variant_after = None if to_task_id else next_variant_cursor(db, item.current_task_id, variant_before)

    adjustment = DifficultyAdjustment(
        plan_item_id=item.id,
        attempt_id=attempt.id,
        trigger_type=suggestion.trigger_type,
        score=suggestion.score,
        from_task_id=item.current_task_id,
        to_task_id=to_task_id,
        evidence_json={
            "consecutive_incomplete_count": item.consecutive_incomplete_count,
            "help_count": item.help_count,
            "self_rating": attempt.self_rating,
            "threshold": get_settings().difficulty_threshold_score,
            "trigger_type": suggestion.trigger_type,
            "score": suggestion.score,
        },
        variant_before=variant_before,
        variant_after=variant_after,
        decision="PENDING",
    )
    db.add(adjustment)
    db.flush()
    return adjustment


def suggestion_payload(db: Session, adjustment: DifficultyAdjustment) -> dict:
    from_task = db.get(Task, adjustment.from_task_id)
    to_task = db.get(Task, adjustment.to_task_id) if adjustment.to_task_id else None

    if to_task is not None:
        message = f"这个任务有点难，我们换一个更简单的：《{to_task.title}》"
    elif adjustment.variant_after is not None:
        message = f"这个任务有点难，我换一种讲法，再陪您做一遍《{from_task.title if from_task else ''}》"
    else:
        message = "这个任务有点难，先歇一歇，等您想做了再来"

    variant_explanation_after = (
        _explanation_for(db, adjustment.from_task_id, adjustment.variant_after)
        if to_task is None and adjustment.variant_after is not None
        else None
    )

    return {
        "adjustment_id": adjustment.id,
        "trigger_type": adjustment.trigger_type,
        "score": adjustment.score,
        "from_task_id": adjustment.from_task_id,
        "from_task_title": from_task.title if from_task else "",
        "from_difficulty": from_task.difficulty if from_task else 0,
        "from_action_text": from_task.action_text if from_task else "",
        "from_explanation_text": (
            _explanation_for(db, adjustment.from_task_id, adjustment.variant_before) if from_task else None
        ),
        "to_task_id": adjustment.to_task_id,
        "to_task_title": to_task.title if to_task else None,
        "to_difficulty": to_task.difficulty if to_task else None,
        "to_action_text": to_task.action_text if to_task else None,
        "variant_after": adjustment.variant_after,
        "variant_explanation_after": variant_explanation_after,
        "message": message,
    }
