from __future__ import annotations

import heapq
from collections import defaultdict

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..errors import ApiError
from ..models import ContentRequest, Task, TaskDependency, Wish

ALGORITHM_VERSION = "demo-v1"
DEFAULT_DAILY_MINUTES = 15
EXPERIENCE_MAX_DIFFICULTY = {"beginner": 2, "intermediate": 3, "advanced": 4}
GARDENING_INTEREST = "gardening"

_DIFFICULTY_HINT = {
    1: "第一次做也不会错，几分钟就能完成",
    2: "步骤简单，慢慢来就好",
    3: "有一点挑战，按步骤做就能成",
    4: "需要多练几次，但一定做得来",
    5: "挑战比较大，建议熟练后再做",
}


def experience_cap(experience: str | None) -> int:
    return EXPERIENCE_MAX_DIFFICULTY.get(experience or "beginner", 2)


def wish_constraints(wish: Wish) -> tuple[bool | None, int]:
    data = wish.constraints_json or {}
    has_balcony = data.get("has_balcony")
    minutes = data.get("daily_minutes")
    minutes = int(minutes) if minutes else DEFAULT_DAILY_MINUTES
    return has_balcony, minutes


def _root_tasks_stmt():
    has_parent = select(TaskDependency.task_id)
    return select(Task).where(
        Task.status == "APPROVED",
        Task.id.not_in(has_parent),
    )


def filter_tasks(db: Session, wish: Wish, limit: int = 3) -> list[Task]:
    has_balcony, minutes = wish_constraints(wish)
    stmt = _root_tasks_stmt().where(
        Task.interest == (wish.interest or "other"),
        Task.min_minutes <= minutes,
        Task.difficulty <= experience_cap(wish.experience),
    )
    if has_balcony is not None:
        stmt = stmt.where(Task.requires_balcony <= (1 if has_balcony else 0))
    stmt = stmt.order_by(Task.difficulty, Task.sort_order, Task.code).limit(limit)
    return list(db.scalars(stmt))


def fallback_tasks(db: Session, wish: Wish, limit: int = 3) -> list[Task]:
    _, minutes = wish_constraints(wish)
    stmt = _root_tasks_stmt().where(Task.min_minutes <= minutes)
    stmt = stmt.order_by(Task.difficulty, Task.requires_balcony, Task.sort_order, Task.code).limit(limit)
    tasks = list(db.scalars(stmt))
    if tasks:
        return tasks
    relaxed = _root_tasks_stmt().order_by(Task.difficulty, Task.min_minutes, Task.sort_order, Task.code).limit(limit)
    return list(db.scalars(relaxed))


def _fallback_reason(wish: Wish) -> str:
    if (wish.interest or "other") != GARDENING_INTEREST:
        return "OUT_OF_SCOPE"
    return "NO_EXACT_MATCH"


def _recommendation_item(task: Task, fallback: bool) -> dict:
    if fallback:
        reason = f"先从这个简单的开始，{task.min_minutes}分钟就能做完"
    else:
        reason = f"{task.min_minutes}分钟就能做完，{_DIFFICULTY_HINT.get(task.difficulty, '慢慢来就好')}"
    return {
        "task_id": task.id,
        "code": task.code,
        "title": task.title,
        "skill_point": task.skill_point,
        "difficulty": task.difficulty,
        "min_minutes": task.min_minutes,
        "requires_balcony": bool(task.requires_balcony),
        "reason": reason,
    }


def build_recommendations(db: Session, wish: Wish, limit: int = 3) -> dict:
    matches = filter_tasks(db, wish, limit)
    fallback = False
    content_request_id: str | None = None

    if not matches:
        fallback = True
        request = db.scalar(select(ContentRequest).where(ContentRequest.wish_id == wish.id))
        if request is None:
            request = ContentRequest(
                wish_id=wish.id,
                goal_snapshot=wish.goal,
                interest=wish.interest,
                reason=_fallback_reason(wish),
                status="OPEN",
            )
            db.add(request)
            db.flush()
        content_request_id = request.id
        matches = fallback_tasks(db, wish, limit)
        if wish.status == "STRUCTURED":
            wish.status = "FALLBACK_REQUIRED"
        db.commit()

    return {
        "wish_id": wish.id,
        "goal": wish.goal,
        "interest": wish.interest,
        "fallback": fallback,
        "content_request_id": content_request_id,
        "candidates": [_recommendation_item(task, fallback) for task in matches],
    }


def validate_start_task(db: Session, wish: Wish, start_task_id: str) -> Task:
    task = db.get(Task, start_task_id)
    if task is None:
        raise ApiError(404, "TASK_NOT_FOUND", "没有找到这个任务")
    if task.status != "APPROVED":
        raise ApiError(422, "TASK_NOT_APPROVED", "这个任务暂时还不能做")
    if wish.interest and task.interest != wish.interest:
        fallback_ids = {candidate.id for candidate in fallback_tasks(db, wish)}
        if wish.status != "FALLBACK_REQUIRED" or task.id not in fallback_ids:
            raise ApiError(422, "TASK_NOT_IN_WISH", "这个任务和您的愿望对不上")
    has_parent = db.scalar(select(TaskDependency).where(TaskDependency.task_id == task.id).limit(1))
    if has_parent is not None:
        raise ApiError(422, "TASK_NOT_START", "这个任务要先做完前面的才能开始")
    return task


def _dependency_map(db: Session) -> tuple[dict[str, set[str]], dict[str, set[str]]]:
    parents: dict[str, set[str]] = defaultdict(set)
    children: dict[str, set[str]] = defaultdict(set)
    for edge in db.scalars(select(TaskDependency)):
        parents[edge.task_id].add(edge.depends_on_task_id)
        children[edge.depends_on_task_id].add(edge.task_id)
    return parents, children


def task_parents(db: Session) -> dict[str, set[str]]:
    parents: dict[str, set[str]] = defaultdict(set)
    for edge in db.scalars(select(TaskDependency)):
        parents[edge.task_id].add(edge.depends_on_task_id)
    return parents


def build_plan_sequence(db: Session, start_task: Task) -> list[Task]:
    parents, children = _dependency_map(db)
    approved = {
        task.id: task
        for task in db.scalars(select(Task).where(Task.status == "APPROVED"))
    }
    if start_task.id not in approved:
        raise ApiError(422, "TASK_NOT_APPROVED", "这个任务暂时还不能做")

    subset: set[str] = {start_task.id}
    queue = [start_task.id]
    while queue:
        current = queue.pop()
        for child_id in children.get(current, set()):
            if child_id in approved and child_id not in subset:
                subset.add(child_id)
                queue.append(child_id)

    indegree = {task_id: len(parents.get(task_id, set()) & subset) for task_id in subset}
    heap: list[tuple[int, int, str, Task]] = []

    def push(task_id: str) -> None:
        task = approved[task_id]
        priority = 0 if task_id == start_task.id else 1
        heapq.heappush(heap, (priority, task.sort_order, task.code, task))

    for task_id, degree in indegree.items():
        if degree == 0:
            push(task_id)

    ordered: list[Task] = []
    while heap:
        _, _, _, task = heapq.heappop(heap)
        ordered.append(task)
        for child_id in sorted(children.get(task.id, set()) & subset):
            indegree[child_id] -= 1
            if indegree[child_id] == 0:
                push(child_id)

    if len(ordered) != len(subset):
        raise ApiError(500, "PLAN_CYCLE", "任务库依赖关系有环，请联系维护者")
    return ordered
