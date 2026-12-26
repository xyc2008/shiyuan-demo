from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user
from ..models import User
from ..schemas import AdjustmentListResponse, AdjustmentUndoResponse
from ..services import learning

router = APIRouter(prefix="/api/v1/difficulty-adjustments", tags=["difficulty"])


@router.get("", response_model=AdjustmentListResponse)
def list_adjustments(
    plan_id: str | None = Query(default=None),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    items = learning.list_adjustments(db, user, plan_id)
    return {"items": items, "total": len(items)}


@router.post("/{adjustment_id}/undo", response_model=AdjustmentUndoResponse)
def undo_adjustment(
    adjustment_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return learning.undo_adjustment(db, user, adjustment_id)
