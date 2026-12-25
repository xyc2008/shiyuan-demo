from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user
from ..models import User
from ..schemas import (
    ClarificationAnswerRequest,
    RecommendationResponse,
    WishCreateRequest,
    WishResponse,
)
from ..services import wishes as wish_service

router = APIRouter(prefix="/api/v1/wishes", tags=["wishes"])


@router.post("", response_model=WishResponse, status_code=201)
def create_wish(
    payload: WishCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return wish_service.create_wish(db, user, payload)


@router.post("/{wish_id}/clarifications", response_model=WishResponse)
def answer_clarification(
    wish_id: str,
    payload: ClarificationAnswerRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return wish_service.answer_clarification(db, user, wish_id, payload)


@router.get("/{wish_id}/recommendations", response_model=RecommendationResponse)
def get_recommendations(
    wish_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return wish_service.get_recommendations(db, user, wish_id)
