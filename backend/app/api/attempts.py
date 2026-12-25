from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user
from ..models import User
from ..schemas import (
    AbandonResponse,
    AttemptCompleteRequest,
    AttemptCreateRequest,
    AttemptResponse,
    CompleteResponse,
    FeedbackRequest,
    FeedbackResponse,
)
from ..services import learning

router = APIRouter(prefix="/api/v1/attempts", tags=["attempts"])


def _attempt_payload(attempt) -> dict:
    return {
        "attempt_id": attempt.id,
        "plan_item_id": attempt.plan_item_id,
        "task_id": attempt.task_id,
        "attempt_no": attempt.attempt_no,
        "status": attempt.status,
        "started_at": attempt.started_at,
    }


@router.post("", response_model=AttemptResponse, status_code=201)
def create_attempt(
    payload: AttemptCreateRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    attempt = learning.start_attempt(db, user, payload.plan_item_id)
    return _attempt_payload(attempt)


@router.post("/{attempt_id}/complete", response_model=CompleteResponse)
def complete_attempt(
    attempt_id: str,
    payload: AttemptCompleteRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return learning.complete_attempt(db, user, attempt_id, payload)


@router.post("/{attempt_id}/abandon", response_model=AbandonResponse)
def abandon_attempt(
    attempt_id: str,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return learning.abandon_attempt(db, user, attempt_id)


@router.post("/{attempt_id}/feedback", response_model=FeedbackResponse)
def submit_feedback(
    attempt_id: str,
    payload: FeedbackRequest,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return learning.submit_feedback(db, user, attempt_id, payload)
