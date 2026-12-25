from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..deps import get_current_user
from ..models import User
from ..schemas import WorksResponse
from ..services import learning

router = APIRouter(prefix="/api/v1/works", tags=["works"])


@router.get("", response_model=WorksResponse)
def list_works(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    return {"items": learning.list_works(db, user)}
