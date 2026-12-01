from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import select

from app.api.deps import CurrentUser, SessionDep, SuperUser
from app.models.user import User
from app.schemas.user import UserPublic, UserUpdate
from app.services import users

router = APIRouter(prefix="/users", tags=["users"])


@router.get("/me", response_model=UserPublic)
def read_me(user: CurrentUser):
    return user


@router.patch("/me", response_model=UserPublic)
def update_me(data: UserUpdate, user: CurrentUser, db: SessionDep):
    return users.update(db, user, data)


@router.get("", response_model=list[UserPublic])
def list_users(
    _: SuperUser,
    db: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0)] = 0,
):
    """Admin only."""
    return db.scalars(select(User).order_by(User.id).limit(limit).offset(offset)).all()
