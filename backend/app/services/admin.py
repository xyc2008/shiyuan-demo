from __future__ import annotations

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models import (
    INTERESTS,
    SKILL_POINTS,
    ContentRequest,
    LearningRecord,
    Plan,
    Task,
    TaskAttempt,
    TaskVariant,
    User,
    Wish,
    Work,
    utcnow,
)
from ..schemas import AdminTaskCreate, AdminTaskUpdate


def _validate_taxonomy(interest: str | None, skill_point: str | None) -> None:
    if interest is not None and interest not in INTERESTS:
        raise ApiError(422, "INVALID_FIELD", "兴趣分类不在可选范围里")
    if skill_point is not None and skill_point not in SKILL_POINTS:
        raise ApiError(422, "INVALID_FIELD", "技能点不在可选范围里")


def _check_easier(db: Session, task_id: str | None, easier_task_id: str | None) -> None:
    if easier_task_id is None:
        return
    if task_id is not None and easier_task_id == task_id:
        raise ApiError(422, "INVALID_FIELD", "「更简单的任务」不能指向自己")
    if db.get(Task, easier_task_id) is None:
        raise ApiError(422, "TASK_REF_NOT_FOUND", "要指向的「更简单的任务」不存在")


def _normalize_variants(variants) -> list[dict]:
    seen: set[int] = set()
    rows: list[dict] = []
    for item in variants:
        if item.variant_no in seen:
            raise ApiError(422, "INVALID_FIELD", "讲法序号不能重复")
        seen.add(item.variant_no)
        rows.append(
            {
                "variant_no": item.variant_no,
                "is_primary": bool(item.is_primary),
                "explanation_text": item.explanation_text.strip(),
            }
        )
    if rows and not any(row["is_primary"] for row in rows):
        rows.sort(key=lambda row: row["variant_no"])
        rows[0]["is_primary"] = True
    return rows


def _replace_variants(db: Session, task: Task, rows: list[dict]) -> None:
    db.execute(delete(TaskVariant).where(TaskVariant.task_id == task.id))
    for row in rows:
        db.add(
            TaskVariant(
                task_id=task.id,
                variant_no=row["variant_no"],
                is_primary=1 if row["is_primary"] else 0,
                explanation_text=row["explanation_text"],
            )
        )


def _task_out(task: Task, variant_count: int) -> dict:
    return {
        "id": task.id,
        "code": task.code,
        "title": task.title,
        "interest": task.interest,
        "skill_point": task.skill_point,
        "action_text": task.action_text,
        "criteria_text": task.criteria_text,
        "materials": list(task.materials_json or []),
        "difficulty": task.difficulty,
        "min_minutes": task.min_minutes,
        "requires_balcony": bool(task.requires_balcony),
        "sort_order": task.sort_order,
        "status": task.status,
        "content_version": task.content_version,
        "easier_task_id": task.easier_task_id,
        "review_note": task.review_note,
        "submitted_at": task.submitted_at,
        "reviewed_at": task.reviewed_at,
        "created_at": task.created_at,
        "updated_at": task.updated_at,
        "variant_count": variant_count,
    }


def _variant_count(db: Session, task_id: str) -> int:
    return int(
        db.scalar(select(func.count()).select_from(TaskVariant).where(TaskVariant.task_id == task_id)) or 0
    )


def get_task_or_404(db: Session, task_id: str) -> Task:
    task = db.get(Task, task_id)
    if task is None:
        raise ApiError(404, "TASK_NOT_FOUND", "这个任务不存在")
    return task


def list_tasks(
    db: Session, *, status: str | None = None, q: str | None = None, limit: int = 50, offset: int = 0
) -> tuple[list[dict], int]:
    stmt = select(Task)
    if status:
        stmt = stmt.where(Task.status == status)
    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(or_(Task.code.ilike(pattern), Task.title.ilike(pattern)))
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    tasks = list(
        db.scalars(stmt.order_by(Task.sort_order, Task.code).offset(offset).limit(limit))
    )
    counts: dict[str, int] = {}
    if tasks:
        ids = [task.id for task in tasks]
        for task_id, count in db.execute(
            select(TaskVariant.task_id, func.count()).where(TaskVariant.task_id.in_(ids)).group_by(TaskVariant.task_id)
        ):
            counts[task_id] = int(count)
    return [_task_out(task, counts.get(task.id, 0)) for task in tasks], total


def create_task(db: Session, payload: AdminTaskCreate) -> dict:
    _validate_taxonomy(payload.interest, payload.skill_point)
    if db.scalar(select(Task).where(Task.code == payload.code)) is not None:
        raise ApiError(409, "TASK_CODE_EXISTS", "这个任务编号已经有了")
    _check_easier(db, None, payload.easier_task_id)

    task = Task(
        code=payload.code,
        title=payload.title,
        interest=payload.interest,
        skill_point=payload.skill_point,
        action_text=payload.action_text,
        criteria_text=payload.criteria_text,
        materials_json=list(payload.materials),
        difficulty=payload.difficulty,
        min_minutes=payload.min_minutes,
        requires_balcony=1 if payload.requires_balcony else 0,
        sort_order=payload.sort_order,
        status="DRAFT",
        content_version=1,
        easier_task_id=payload.easier_task_id,
        created_by="admin",
    )
    db.add(task)
    db.flush()

    rows = _normalize_variants(payload.variants)
    if not rows:
        rows = [{"variant_no": 1, "is_primary": True, "explanation_text": payload.action_text}]
    _replace_variants(db, task, rows)
    db.commit()
    db.refresh(task)
    return _task_out(task, _variant_count(db, task.id))


def update_task(db: Session, task: Task, payload: AdminTaskUpdate) -> dict:
    provided = payload.model_fields_set
    non_nullable = {
        "code",
        "title",
        "interest",
        "skill_point",
        "action_text",
        "criteria_text",
        "materials",
        "difficulty",
        "min_minutes",
        "requires_balcony",
        "sort_order",
        "variants",
    }
    for field in provided & non_nullable:
        if getattr(payload, field) is None:
            raise ApiError(422, "INVALID_FIELD", "这个字段不能留空")

    changed = False
    if "code" in provided and payload.code != task.code:
        if db.scalar(select(Task).where(Task.code == payload.code, Task.id != task.id)) is not None:
            raise ApiError(409, "TASK_CODE_EXISTS", "这个任务编号已经有了")
        task.code = payload.code
        changed = True

    if "interest" in provided or "skill_point" in provided:
        _validate_taxonomy(
            payload.interest if "interest" in provided else task.interest,
            payload.skill_point if "skill_point" in provided else task.skill_point,
        )

    if "easier_task_id" in provided and payload.easier_task_id != task.easier_task_id:
        _check_easier(db, task.id, payload.easier_task_id)
        task.easier_task_id = payload.easier_task_id
        changed = True

    simple_fields = (
        "title",
        "interest",
        "skill_point",
        "action_text",
        "criteria_text",
        "difficulty",
        "min_minutes",
        "sort_order",
    )
    for field in simple_fields:
        if field in provided:
            value = getattr(payload, field)
            if getattr(task, field) != value:
                setattr(task, field, value)
                changed = True

    if "materials" in provided:
        materials = list(payload.materials)
        if list(task.materials_json or []) != materials:
            task.materials_json = materials
            changed = True

    if "requires_balcony" in provided:
        balcony = 1 if payload.requires_balcony else 0
        if task.requires_balcony != balcony:
            task.requires_balcony = balcony
            changed = True

    if "variants" in provided:
        rows = _normalize_variants(payload.variants)
        _replace_variants(db, task, rows)
        changed = True

    if changed:
        task.content_version = task.content_version + 1
        task.updated_at = utcnow()
    db.commit()
    db.refresh(task)
    return _task_out(task, _variant_count(db, task.id))


def submit_task(db: Session, task: Task) -> dict:
    if task.status not in ("DRAFT", "REJECTED"):
        raise ApiError(409, "INVALID_STATUS_TRANSITION", "现在不能提交审核")
    task.status = "IN_REVIEW"
    task.submitted_at = utcnow()
    task.review_note = None
    task.reviewed_by = None
    task.reviewed_at = None
    db.commit()
    db.refresh(task)
    return _task_out(task, _variant_count(db, task.id))


def review_task(db: Session, task: Task, decision: str, note: str | None) -> dict:
    if task.status != "IN_REVIEW":
        raise ApiError(409, "INVALID_STATUS_TRANSITION", "只有待审核的任务才能审核")
    task.status = "APPROVED" if decision == "APPROVE" else "REJECTED"
    task.reviewed_by = "admin"
    task.reviewed_at = utcnow()
    trimmed = (note or "").strip()
    task.review_note = trimmed or None
    db.commit()
    db.refresh(task)
    return _task_out(task, _variant_count(db, task.id))


def archive_task(db: Session, task: Task) -> dict:
    if task.status != "ARCHIVED":
        task.status = "ARCHIVED"
        db.commit()
        db.refresh(task)
    return _task_out(task, _variant_count(db, task.id))


def _content_request_out(row: ContentRequest) -> dict:
    return {
        "id": row.id,
        "wish_id": row.wish_id,
        "goal_snapshot": row.goal_snapshot,
        "interest": row.interest,
        "reason": row.reason,
        "status": row.status,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def list_content_requests(db: Session, *, status: str | None = None) -> tuple[list[dict], int]:
    stmt = select(ContentRequest)
    if status:
        stmt = stmt.where(ContentRequest.status == status)
    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    rows = list(db.scalars(stmt.order_by(ContentRequest.created_at.desc())))
    return [_content_request_out(row) for row in rows], total


def update_content_request(db: Session, request_id: str, status: str) -> dict:
    row = db.get(ContentRequest, request_id)
    if row is None:
        raise ApiError(404, "CONTENT_REQUEST_NOT_FOUND", "这条内容缺口记录不存在")
    row.status = status
    row.updated_at = utcnow()
    db.commit()
    db.refresh(row)
    return _content_request_out(row)


def _count_by(db: Session, column, model) -> dict[str, int]:
    return {
        (key if key is not None else "unknown"): int(count)
        for key, count in db.execute(select(column, func.count()).select_from(model).group_by(column))
    }


def _total(db: Session, model) -> int:
    return int(db.scalar(select(func.count()).select_from(model)) or 0)


def stats(db: Session) -> dict:
    return {
        "tasks": _count_by(db, Task.status, Task),
        "content_requests": _count_by(db, ContentRequest.status, ContentRequest),
        "wishes": {
            "total": _total(db, Wish),
            "by_status": _count_by(db, Wish.status, Wish),
            "by_interest": _count_by(db, Wish.interest, Wish),
            "by_error_code": _count_by(db, Wish.last_error_code, Wish),
        },
        "users": _total(db, User),
        "plans": _total(db, Plan),
        "works": _total(db, Work),
        "attempts": _total(db, TaskAttempt),
        "learning_records": _total(db, LearningRecord),
    }
