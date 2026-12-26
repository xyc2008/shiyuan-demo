from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user
from ..errors import ApiError
from ..models import User
from ..schemas import (
    CurrentTaskResponse,
    NextVariantResponse,
    PlanCreateRequest,
    PlanListResponse,
    PlanResponse,
)
from ..services import learning

router = APIRouter(prefix="/api/v1/plans", tags=["plans"])


@router.get("", response_model=PlanListResponse)
def list_plans(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return {"items": learning.list_plans(db, user)}


@router.post("", response_model=PlanResponse, status_code=201)
def create_plan(
    payload: PlanCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return learning.create_plan(db, user, payload.wish_id, payload.start_task_id)


@router.get("/{plan_id}/current-task", response_model=CurrentTaskResponse)
def get_current_task(
    plan_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    plan = learning.owned_plan(db, user, plan_id)
    payload = learning.current_task_payload(db, plan)
    if payload is None:
        raise ApiError(409, "PLAN_COMPLETED", "这个计划的任务都完成啦")
    return payload


@router.post("/{plan_id}/current-task/next-variant", response_model=NextVariantResponse)
def next_variant(
    plan_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return learning.next_task_variant(db, user, plan_id)
