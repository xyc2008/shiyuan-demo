from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user
from ..models import User
from ..schemas import DecisionRequest, DecisionResponse
from ..services import learning

router = APIRouter(prefix="/api/v1/difficulty-decisions", tags=["difficulty"])


@router.post("/{adjustment_id}", response_model=DecisionResponse)
def decide(
    adjustment_id: str,
    payload: DecisionRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return learning.decide_adjustment(db, user, adjustment_id, payload.decision)
