from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models import (
    Asset,
    DifficultyAdjustment,
    LearningRecord,
    Plan,
    PlanItem,
    Task,
    TaskAttempt,
    TaskVariant,
    User,
    Wish,
    Work,
    utcnow,
)
from .difficulty import (
    Suggestion,
    create_adjustment,
    evaluate,
    next_variant_cursor,
    pending_adjustment,
    suggestion_payload,
)
from .matching import ALGORITHM_VERSION, build_plan_sequence, task_parents, validate_start_task


def _plan_or_404(db: Session, plan_id: str) -> Plan:
    plan = db.get(Plan, plan_id)
    if plan is None:
        raise ApiError(404, "PLAN_NOT_FOUND", "没有找到这个计划")
    return plan


def owned_plan(db: Session, user: User, plan_id: str) -> Plan:
    plan = _plan_or_404(db, plan_id)
    if plan.user_id != user.id:
        raise ApiError(404, "PLAN_NOT_FOUND", "没有找到这个计划")
    return plan


def owned_item(db: Session, user: User, plan_item_id: str) -> tuple[Plan, PlanItem]:
    item = db.get(PlanItem, plan_item_id)
    if item is None:
        raise ApiError(404, "PLAN_ITEM_NOT_FOUND", "没有找到这个任务")
    plan = _plan_or_404(db, item.plan_id)
    if plan.user_id != user.id:
        raise ApiError(404, "PLAN_ITEM_NOT_FOUND", "没有找到这个任务")
    return plan, item


def _attempt_scope(db: Session, user: User, attempt_id: str) -> tuple[TaskAttempt, Plan, PlanItem]:
    attempt = db.get(TaskAttempt, attempt_id)
    if attempt is None:
        raise ApiError(404, "ATTEMPT_NOT_FOUND", "没有找到这次练习")
    item = db.get(PlanItem, attempt.plan_item_id)
    if item is None:
        raise ApiError(404, "ATTEMPT_NOT_FOUND", "没有找到这次练习")
    plan = _plan_or_404(db, item.plan_id)
    if plan.user_id != user.id:
        raise ApiError(404, "ATTEMPT_NOT_FOUND", "没有找到这次练习")
    return attempt, plan, item


def _variant_for(db: Session, item: PlanItem, task: Task) -> TaskVariant | None:
    variants = list(
        db.scalars(select(TaskVariant).where(TaskVariant.task_id == task.id).order_by(TaskVariant.variant_no))
    )
    if not variants:
        return None
    wanted = item.variant_cursor + 1
    for variant in variants:
        if variant.variant_no == wanted:
            return variant
    for variant in variants:
        if variant.is_primary:
            return variant
    return variants[0]


def _asset_url(asset_id: str | None, path: str) -> str | None:
    return f"/api/v1/assets/{asset_id}/{path}" if asset_id else None


def task_card(task: Task, variant: TaskVariant | None) -> dict:
    return {
        "task_id": task.id,
        "code": task.code,
        "title": task.title,
        "skill_point": task.skill_point,
        "action_text": task.action_text,
        "criteria_text": task.criteria_text,
        "materials": list(task.materials_json or []),
        "difficulty": task.difficulty,
        "min_minutes": task.min_minutes,
        "variant_no": variant.variant_no if variant else 1,
        "explanation_text": variant.explanation_text if variant else "",
        "example_image_url": _asset_url(variant.example_asset_id, "file") if variant else None,
        "audio_url": _asset_url(variant.audio_asset_id, "file") if variant else None,
    }


def current_task_payload(db: Session, plan: Plan) -> dict | None:
    if plan.current_plan_item_id is None:
        return None
    item = db.get(PlanItem, plan.current_plan_item_id)
    if item is None:
        return None
    task = db.get(Task, item.current_task_id)
    if task is None:
        raise ApiError(500, "TASK_MISSING", "任务内容丢失，请联系维护者")
    variant = _variant_for(db, item, task)
    total = db.scalar(select(func.count()).select_from(PlanItem).where(PlanItem.plan_id == plan.id)) or 0
    completed = (
        db.scalar(
            select(func.count())
            .select_from(PlanItem)
            .where(PlanItem.plan_id == plan.id, PlanItem.status == "COMPLETED")
        )
        or 0
    )
    return {
        "plan_id": plan.id,
        "plan_item_id": item.id,
        "position": item.position,
        "item_status": item.status,
        "total_items": int(total),
        "completed_items": int(completed),
        "task": task_card(task, variant),
    }


def create_plan(db: Session, user: User, wish_id: str, start_task_id: str) -> dict:
    wish = db.get(Wish, wish_id)
    if wish is None or wish.user_id != user.id:
        raise ApiError(404, "WISH_NOT_FOUND", "没有找到这个愿望")

    existing = db.scalar(select(Plan).where(Plan.wish_id == wish.id))
    if existing is not None:
        return _plan_payload(db, existing)

    if wish.status == "NEEDS_CLARIFICATION":
        raise ApiError(409, "CLARIFICATION_REQUIRED", "还需要您回答一个问题")

    start_task = validate_start_task(db, wish, start_task_id)
    sequence = build_plan_sequence(db, start_task)

    plan = Plan(
        user_id=user.id,
        wish_id=wish.id,
        start_task_id=start_task.id,
        algorithm_version=ALGORITHM_VERSION,
        status="ACTIVE",
    )
    db.add(plan)
    db.flush()

    items: list[PlanItem] = []
    for position, task in enumerate(sequence, start=1):
        item = PlanItem(
            plan_id=plan.id,
            position=position,
            original_task_id=task.id,
            current_task_id=task.id,
            status="AVAILABLE" if position == 1 else "LOCKED",
        )
        items.append(item)
    db.add_all(items)
    db.flush()

    plan.current_plan_item_id = items[0].id
    wish.status = "PLANNED"
    db.commit()
    return _plan_payload(db, plan)


def _plan_payload(db: Session, plan: Plan) -> dict:
    total = db.scalar(select(func.count()).select_from(PlanItem).where(PlanItem.plan_id == plan.id)) or 0
    return {
        "plan_id": plan.id,
        "wish_id": plan.wish_id,
        "status": plan.status,
        "start_task_id": plan.start_task_id,
        "total_items": int(total),
        "current_plan_item_id": plan.current_plan_item_id,
    }


def start_attempt(db: Session, user: User, plan_item_id: str) -> TaskAttempt:
    plan, item = owned_item(db, user, plan_item_id)
    if item.status == "LOCKED":
        raise ApiError(409, "TASK_LOCKED", "请先完成前面的任务")
    if item.status == "COMPLETED":
        raise ApiError(409, "TASK_ALREADY_COMPLETED", "这个任务已经完成啦")

    existing = list(
        db.scalars(
            select(TaskAttempt)
            .where(TaskAttempt.plan_item_id == item.id, TaskAttempt.status == "IN_PROGRESS")
            .order_by(TaskAttempt.attempt_no.desc())
        )
    )
    for attempt in existing:
        if attempt.task_id == item.current_task_id:
            return attempt

    task = db.get(Task, item.current_task_id)
    if task is None:
        raise ApiError(500, "TASK_MISSING", "任务内容丢失，请联系维护者")

    if existing:
        now = utcnow()
        for attempt in existing:
            attempt.status = "ABANDONED"
            attempt.ended_at = now
        db.flush()

    last_no = db.scalar(
        select(func.max(TaskAttempt.attempt_no)).where(TaskAttempt.plan_item_id == item.id)
    )
    attempt = TaskAttempt(
        plan_item_id=item.id,
        task_id=task.id,
        task_content_version=task.content_version,
        attempt_no=(last_no or 0) + 1,
        status="IN_PROGRESS",
    )
    item.status = "IN_PROGRESS"
    db.add(attempt)
    db.commit()
    return attempt


def _work_payload(work: Work) -> dict:
    return {
        "work_id": work.id,
        "plan_item_id": work.plan_item_id,
        "task_id": work.task_id,
        "title": work.title_snapshot,
        "completed_at": work.completed_at,
        "note": work.note,
        "image_asset_id": work.image_asset_id,
        "image_url": _asset_url(work.image_asset_id, "file"),
    }


def _complete_payload(
    db: Session, plan: Plan, attempt: TaskAttempt, record: LearningRecord, work: Work
) -> dict:
    return {
        "learning_record_id": record.id,
        "attempt_id": attempt.id,
        "work": _work_payload(work),
        "plan_status": plan.status,
        "next": current_task_payload(db, plan) if plan.current_plan_item_id else None,
    }


def _advance_plan(db: Session, plan: Plan, now) -> None:
    db.flush()
    items = list(
        db.scalars(select(PlanItem).where(PlanItem.plan_id == plan.id).order_by(PlanItem.position))
    )
    parents = task_parents(db)
    plan_task_ids = {item.original_task_id for item in items} | {item.current_task_id for item in items}
    done_task_ids: set[str] = set()
    for item in items:
        if item.status == "COMPLETED":
            done_task_ids.add(item.original_task_id)
            done_task_ids.add(item.current_task_id)

    for item in items:
        if item.status == "LOCKED":
            wanted = parents.get(item.original_task_id, set()) & plan_task_ids
            if not wanted - done_task_ids:
                item.status = "AVAILABLE"
            break
        if item.status != "COMPLETED":
            break

    available = next((item for item in items if item.status == "AVAILABLE"), None)
    if available is None:
        in_progress = next((item for item in items if item.status == "IN_PROGRESS"), None)
        if in_progress is not None:
            plan.current_plan_item_id = in_progress.id
            return
        plan.current_plan_item_id = None
        plan.status = "COMPLETED"
        plan.completed_at = now
    else:
        plan.current_plan_item_id = available.id


def _check_image_asset(db: Session, user: User, asset_id: str | None) -> None:
    if not asset_id:
        return
    asset = db.get(Asset, asset_id)
    if asset is None or (asset.owner_user_id is not None and asset.owner_user_id != user.id):
        raise ApiError(422, "ASSET_NOT_FOUND", "没有找到这张照片")


def complete_attempt(db: Session, user: User, attempt_id: str, payload) -> dict:
    attempt, plan, item = _attempt_scope(db, user, attempt_id)
    if attempt.task_id != item.current_task_id:
        raise ApiError(409, "ATTEMPT_STALE", "任务已经换了，请重新开始")

    if attempt.status == "COMPLETED":
        record = db.scalar(select(LearningRecord).where(LearningRecord.plan_item_id == item.id))
        work = db.scalar(select(Work).where(Work.plan_item_id == item.id))
        if record is None or work is None:
            raise ApiError(409, "ATTEMPT_NOT_ACTIVE", "这次练习已经结束了")
        return _complete_payload(db, plan, attempt, record, work)

    if attempt.status != "IN_PROGRESS":
        raise ApiError(409, "ATTEMPT_NOT_ACTIVE", "这次练习已经结束了，请重新开始")

    _check_image_asset(db, user, payload.image_asset_id)
    now = utcnow()

    attempt.status = "COMPLETED"
    attempt.ended_at = now
    if payload.self_rating is not None:
        attempt.self_rating = payload.self_rating

    record = db.scalar(select(LearningRecord).where(LearningRecord.plan_item_id == item.id))
    if record is None:
        record = LearningRecord(
            user_id=user.id,
            plan_id=plan.id,
            plan_item_id=item.id,
            task_id=attempt.task_id,
            task_content_version=attempt.task_content_version,
            attempt_id=attempt.id,
            completed_at=now,
        )
        db.add(record)

    work = db.scalar(select(Work).where(Work.plan_item_id == item.id))
    task = db.get(Task, attempt.task_id)
    if work is None:
        work = Work(
            user_id=user.id,
            plan_item_id=item.id,
            task_id=attempt.task_id,
            title_snapshot=task.title if task else "",
            completed_at=now,
            note=payload.note,
            image_asset_id=payload.image_asset_id,
        )
        db.add(work)
    else:
        if payload.note is not None:
            work.note = payload.note
        if payload.image_asset_id is not None:
            work.image_asset_id = payload.image_asset_id

    item.status = "COMPLETED"
    item.completed_at = now
    item.consecutive_incomplete_count = 0
    item.help_count = 0
    db.flush()

    _advance_plan(db, plan, now)
    db.commit()
    return _complete_payload(db, plan, attempt, record, work)


def _maybe_suggest(db: Session, attempt: TaskAttempt, item: PlanItem, suggestion: Suggestion) -> dict | None:
    existing = pending_adjustment(db, item.id)
    adjustment = existing or create_adjustment(db, attempt, item, suggestion)
    return suggestion_payload(db, adjustment)


def abandon_attempt(db: Session, user: User, attempt_id: str) -> dict:
    attempt, _plan, item = _attempt_scope(db, user, attempt_id)
    if attempt.status != "IN_PROGRESS":
        raise ApiError(409, "ATTEMPT_NOT_ACTIVE", "这次练习已经结束了")

    now = utcnow()
    attempt.status = "ABANDONED"
    attempt.ended_at = now
    item.consecutive_incomplete_count = item.consecutive_incomplete_count + 1
    if item.status == "IN_PROGRESS":
        item.status = "AVAILABLE"
    db.flush()

    suggestion = evaluate(
        consecutive_incomplete_count=item.consecutive_incomplete_count,
        help_count=item.help_count,
        self_rating=None,
    )
    payload = _maybe_suggest(db, attempt, item, suggestion) if suggestion else None
    db.commit()
    return {
        "attempt_id": attempt.id,
        "plan_item_id": item.id,
        "consecutive_incomplete_count": item.consecutive_incomplete_count,
        "suggestion": payload,
    }


def submit_feedback(db: Session, user: User, attempt_id: str, payload) -> dict:
    attempt, _plan, item = _attempt_scope(db, user, attempt_id)
    if attempt.status != "IN_PROGRESS":
        raise ApiError(409, "ATTEMPT_NOT_ACTIVE", "这次练习已经结束了")

    if payload.self_rating is not None:
        attempt.self_rating = payload.self_rating
    if payload.used_help:
        attempt.help_count = attempt.help_count + 1
        item.help_count = item.help_count + 1
    db.flush()

    suggestion = evaluate(
        consecutive_incomplete_count=item.consecutive_incomplete_count,
        help_count=item.help_count,
        self_rating=payload.self_rating,
    )
    suggestion_data = _maybe_suggest(db, attempt, item, suggestion) if suggestion else None
    db.commit()
    return {"attempt_id": attempt.id, "plan_item_id": item.id, "suggestion": suggestion_data}


def _close_active_attempts(db: Session, item: PlanItem) -> None:
    now = utcnow()
    attempts = db.scalars(
        select(TaskAttempt).where(
            TaskAttempt.plan_item_id == item.id, TaskAttempt.status == "IN_PROGRESS"
        )
    )
    for attempt in attempts:
        attempt.status = "ABANDONED"
        attempt.ended_at = now
    if item.status == "IN_PROGRESS":
        item.status = "AVAILABLE"


def _owned_adjustment(db: Session, user: User, adjustment_id: str) -> tuple[DifficultyAdjustment, Plan, PlanItem]:
    adjustment = db.get(DifficultyAdjustment, adjustment_id)
    if adjustment is None:
        raise ApiError(404, "ADJUSTMENT_NOT_FOUND", "没有找到这条建议")
    item = db.get(PlanItem, adjustment.plan_item_id)
    if item is None:
        raise ApiError(404, "ADJUSTMENT_NOT_FOUND", "没有找到这条建议")
    plan = db.get(Plan, item.plan_id)
    if plan is None or plan.user_id != user.id:
        raise ApiError(404, "ADJUSTMENT_NOT_FOUND", "没有找到这条建议")
    return adjustment, plan, item


def _revert_block_reason(item: PlanItem, adjustment: DifficultyAdjustment) -> str | None:
    if adjustment.decision != "ACCEPT":
        if adjustment.decision == "PENDING":
            return "这条建议还没有处理，不用撤销"
        return "这条建议当时没有采纳，不用撤销"
    if adjustment.reverted_at is not None:
        return "这条调整已经撤销过了"
    if item.status == "COMPLETED":
        return "这个任务已经完成了，不能再改回去"
    if adjustment.to_task_id:
        if item.current_task_id != adjustment.to_task_id:
            return "后面的操作已经把任务换过了，这条调整不能单独撤销"
    elif adjustment.variant_after is not None:
        if item.variant_cursor != adjustment.variant_after:
            return "后面的操作已经换过讲法了，这条调整不能单独撤销"
    else:
        return "这条建议当时没有改动任务"
    return None


def _adjustment_payload(db: Session, adjustment: DifficultyAdjustment, item: PlanItem) -> dict:
    from_task = db.get(Task, adjustment.from_task_id)
    to_task = db.get(Task, adjustment.to_task_id) if adjustment.to_task_id else None
    reason = _revert_block_reason(item, adjustment)
    return {
        "adjustment_id": adjustment.id,
        "plan_id": item.plan_id,
        "plan_item_id": item.id,
        "trigger_type": adjustment.trigger_type,
        "score": adjustment.score,
        "from_task_id": adjustment.from_task_id,
        "from_task_title": from_task.title if from_task else "",
        "from_difficulty": from_task.difficulty if from_task else 0,
        "to_task_id": adjustment.to_task_id,
        "to_task_title": to_task.title if to_task else None,
        "to_difficulty": to_task.difficulty if to_task else None,
        "variant_before": adjustment.variant_before,
        "variant_after": adjustment.variant_after,
        "decision": adjustment.decision,
        "can_undo": reason is None,
        "undo_block_reason": reason,
        "created_at": adjustment.created_at,
        "decided_at": adjustment.decided_at,
        "reverted_at": adjustment.reverted_at,
    }


def list_adjustments(db: Session, user: User, plan_id: str | None = None) -> list[dict]:
    stmt = (
        select(DifficultyAdjustment, PlanItem)
        .join(PlanItem, DifficultyAdjustment.plan_item_id == PlanItem.id)
        .join(Plan, PlanItem.plan_id == Plan.id)
        .where(Plan.user_id == user.id)
        .order_by(DifficultyAdjustment.created_at.desc(), DifficultyAdjustment.id.desc())
    )
    if plan_id:
        stmt = stmt.where(Plan.id == plan_id)
    rows = db.execute(stmt).all()
    return [_adjustment_payload(db, adjustment, item) for adjustment, item in rows]


def undo_adjustment(db: Session, user: User, adjustment_id: str) -> dict:
    adjustment, plan, item = _owned_adjustment(db, user, adjustment_id)
    reason = _revert_block_reason(item, adjustment)
    if reason is not None:
        raise ApiError(409, "ADJUSTMENT_NOT_REVERTIBLE", reason)

    now = utcnow()
    if adjustment.to_task_id:
        item.current_task_id = adjustment.from_task_id
    item.variant_cursor = adjustment.variant_before or 0
    adjustment.reverted_at = now
    db.flush()
    _close_active_attempts(db, item)
    db.commit()

    current = current_task_payload(db, plan) if plan.current_plan_item_id else None
    return {
        "adjustment_id": adjustment.id,
        "reverted_at": now,
        "current_task": current["task"] if current else None,
    }


def next_task_variant(db: Session, user: User, plan_id: str) -> dict:
    plan = owned_plan(db, user, plan_id)
    item = db.get(PlanItem, plan.current_plan_item_id) if plan.current_plan_item_id else None
    if item is None:
        raise ApiError(409, "PLAN_COMPLETED", "这个计划的任务都完成啦")
    if item.status == "COMPLETED":
        raise ApiError(409, "TASK_ALREADY_COMPLETED", "这个任务已经完成啦")

    next_cursor = next_variant_cursor(db, item.current_task_id, item.variant_cursor)
    changed = next_cursor is not None
    if changed:
        item.variant_cursor = next_cursor
        db.commit()

    payload = current_task_payload(db, plan)
    if payload is None:
        raise ApiError(409, "PLAN_COMPLETED", "这个计划的任务都完成啦")
    return {"changed": changed, "current_task": payload}


def decide_adjustment(db: Session, user: User, adjustment_id: str, decision: str) -> dict:
    adjustment, plan, item = _owned_adjustment(db, user, adjustment_id)

    applied = False
    if adjustment.decision == "PENDING":
        adjustment.decision = decision
        adjustment.decided_at = utcnow()
        if decision == "ACCEPT" and item.status != "COMPLETED":
            if adjustment.to_task_id:
                item.current_task_id = adjustment.to_task_id
                item.variant_cursor = 0
                applied = True
            elif adjustment.variant_after is not None:
                item.variant_cursor = adjustment.variant_after
                applied = True
            if applied:
                _close_active_attempts(db, item)
                item.consecutive_incomplete_count = 0
                item.help_count = 0
        db.commit()

    current = current_task_payload(db, plan) if plan.current_plan_item_id else None
    return {
        "adjustment_id": adjustment.id,
        "decision": adjustment.decision,
        "applied": applied,
        "current_task": current["task"] if current else None,
    }


def list_works(db: Session, user: User) -> list[dict]:
    works = db.scalars(
        select(Work).where(Work.user_id == user.id).order_by(Work.completed_at.desc(), Work.id)
    )
    return [_work_payload(work) for work in works]


def list_plans(db: Session, user: User) -> list[dict]:
    plans = list(
        db.scalars(select(Plan).where(Plan.user_id == user.id).order_by(Plan.created_at.desc(), Plan.id))
    )
    result: list[dict] = []
    for plan in plans:
        counts = dict(
            db.execute(
                select(PlanItem.status, func.count())
                .where(PlanItem.plan_id == plan.id)
                .group_by(PlanItem.status)
            ).all()
        )
        current_title = None
        if plan.current_plan_item_id:
            item = db.get(PlanItem, plan.current_plan_item_id)
            task = db.get(Task, item.current_task_id) if item else None
            current_title = task.title if task else None
        result.append(
            {
                "plan_id": plan.id,
                "wish_id": plan.wish_id,
                "status": plan.status,
                "total_items": int(sum(counts.values())),
                "completed_items": int(counts.get("COMPLETED", 0)),
                "current_plan_item_id": plan.current_plan_item_id,
                "current_task_title": current_title,
                "created_at": plan.created_at,
                "completed_at": plan.completed_at,
            }
        )
    return result


def update_work(db: Session, user: User, work_id: str, payload) -> dict:
    work = db.get(Work, work_id)
    if work is None or work.user_id != user.id:
        raise ApiError(404, "WORK_NOT_FOUND", "没有找到这件作品")
    fields = payload.model_fields_set
    if "note" in fields:
        work.note = payload.note
    if "image_asset_id" in fields:
        _check_image_asset(db, user, payload.image_asset_id)
        work.image_asset_id = payload.image_asset_id
    db.commit()
    return _work_payload(work)
