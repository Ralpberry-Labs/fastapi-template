"""User data access. Keeping queries here (not in routes) makes them reusable and easy to test."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import DUMMY_HASH, hash_password, verify_password
from app.models.user import User
from app.schemas.user import UserCreate, UserUpdate


def get_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.lower()))


def create(db: Session, data: UserCreate, *, is_superuser: bool = False) -> User:
    user = User(
        email=data.email.lower(),
        full_name=data.full_name,
        hashed_password=hash_password(data.password),
        is_superuser=is_superuser,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def update(db: Session, user: User, data: UserUpdate) -> User:
    changes = data.model_dump(exclude_unset=True)  # only fields the client actually sent
    if "password" in changes:
        password = changes.pop("password")
        if password is not None:
            user.hashed_password = hash_password(password)
    for field, value in changes.items():
        setattr(user, field, value)
    db.commit()
    db.refresh(user)
    return user


def authenticate(db: Session, email: str, password: str) -> User | None:
    user = get_by_email(db, email)
    if user is None:
        verify_password(password, DUMMY_HASH)  # same work as a real check
        return None
    if not verify_password(password, user.hashed_password):
        return None
    return user


def ensure_superuser(db: Session, email: str, password: str) -> User:
    """Idempotent: creates the first superuser only if it does not exist."""
    existing = get_by_email(db, email)
    if existing:
        return existing
    return create(db, UserCreate(email=email, password=password), is_superuser=True)
