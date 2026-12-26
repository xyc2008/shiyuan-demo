from __future__ import annotations

import hmac

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..errors import ApiError
from ..schemas import (
    AdminReviewRequest,
    AdminTaskCreate,
    AdminTaskListResponse,
    AdminTaskOut,
    AdminTaskUpdate,
    ContentRequestListResponse,
    ContentRequestOut,
    ContentRequestUpdateRequest,
)
from ..services import admin as admin_service


def require_admin(
    x_admin_token: str | None = Header(default=None),
    authorization: str | None = Header(default=None),
) -> None:
    settings = get_settings()
    if not settings.admin_token:
        raise ApiError(503, "ADMIN_NOT_CONFIGURED", "管理后台还没设置口令")
    provided = (x_admin_token or "").strip()
    if not provided and authorization and authorization.lower().startswith("bearer "):
        provided = authorization[7:].strip()
    if not provided or not hmac.compare_digest(
        provided.encode("utf-8"), settings.admin_token.encode("utf-8")
    ):
        raise ApiError(403, "ADMIN_FORBIDDEN", "管理口令不对")


router = APIRouter(
    prefix="/api/v1/admin", tags=["admin"], dependencies=[Depends(require_admin)]
)


@router.get("/tasks", response_model=AdminTaskListResponse)
def list_tasks(
    status: str | None = Query(default=None),
    q: str | None = Query(default=None),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> AdminTaskListResponse:
    items, total = admin_service.list_tasks(db, status=status, q=q, limit=limit, offset=offset)
    return AdminTaskListResponse(items=items, total=total)


@router.post("/tasks", response_model=AdminTaskOut, status_code=201)
def create_task(payload: AdminTaskCreate, db: Session = Depends(get_db)) -> AdminTaskOut:
    return AdminTaskOut(**admin_service.create_task(db, payload))


@router.patch("/tasks/{task_id}", response_model=AdminTaskOut)
def update_task(
    task_id: str, payload: AdminTaskUpdate, db: Session = Depends(get_db)
) -> AdminTaskOut:
    task = admin_service.get_task_or_404(db, task_id)
    return AdminTaskOut(**admin_service.update_task(db, task, payload))


@router.post("/tasks/{task_id}/submit", response_model=AdminTaskOut)
def submit_task(task_id: str, db: Session = Depends(get_db)) -> AdminTaskOut:
    task = admin_service.get_task_or_404(db, task_id)
    return AdminTaskOut(**admin_service.submit_task(db, task))


@router.post("/tasks/{task_id}/review", response_model=AdminTaskOut)
def review_task(
    task_id: str, payload: AdminReviewRequest, db: Session = Depends(get_db)
) -> AdminTaskOut:
    task = admin_service.get_task_or_404(db, task_id)
    return AdminTaskOut(**admin_service.review_task(db, task, payload.decision, payload.note))


@router.post("/tasks/{task_id}/archive", response_model=AdminTaskOut)
def archive_task(task_id: str, db: Session = Depends(get_db)) -> AdminTaskOut:
    task = admin_service.get_task_or_404(db, task_id)
    return AdminTaskOut(**admin_service.archive_task(db, task))


@router.get("/content-requests", response_model=ContentRequestListResponse)
def list_content_requests(
    status: str | None = Query(default=None), db: Session = Depends(get_db)
) -> ContentRequestListResponse:
    items, total = admin_service.list_content_requests(db, status=status)
    return ContentRequestListResponse(items=items, total=total)


@router.patch("/content-requests/{request_id}", response_model=ContentRequestOut)
def update_content_request(
    request_id: str, payload: ContentRequestUpdateRequest, db: Session = Depends(get_db)
) -> ContentRequestOut:
    return ContentRequestOut(**admin_service.update_content_request(db, request_id, payload.status))


@router.get("/stats")
def admin_stats(db: Session = Depends(get_db)) -> dict:
    return admin_service.stats(db)
