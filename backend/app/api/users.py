from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from ..db import get_db
from ..models import User
from ..schemas import AnonymousUserResponse
from ..security import hash_token, new_access_token

router = APIRouter(prefix="/api/v1/users", tags=["users"])


@router.post("/anonymous", response_model=AnonymousUserResponse, status_code=201)
def create_anonymous_user(db: Session = Depends(get_db)) -> AnonymousUserResponse:
    token = new_access_token()
    user = User(access_token_hash=hash_token(token))
    db.add(user)
    db.commit()
    return AnonymousUserResponse(user_id=user.id, access_token=token)
