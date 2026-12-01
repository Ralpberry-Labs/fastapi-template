from datetime import datetime

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class UserBase(BaseModel):
    email: EmailStr
    full_name: str | None = Field(default=None, max_length=200)


class UserCreate(UserBase):
    password: str = Field(min_length=8, max_length=128)


class UserUpdate(BaseModel):
    """PATCH body: every field optional; only sent fields are changed."""

    full_name: str | None = Field(default=None, max_length=200)
    password: str | None = Field(default=None, min_length=8, max_length=128)


class UserPublic(UserBase):
    """What the API returns. Never includes the password hash."""

    model_config = ConfigDict(from_attributes=True)  # build from ORM objects

    id: int
    is_active: bool
    is_superuser: bool
    created_at: datetime
