from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.item import Item
from app.models.user import User
from app.schemas.item import ItemCreate, ItemUpdate


def list_for_user(db: Session, user: User, *, limit: int, offset: int, q: str | None = None) -> tuple[list[Item], int]:
    stmt = select(Item)
    if not user.is_superuser:
        stmt = stmt.where(Item.owner_id == user.id)  # authorization in the query itself
    if q:
        stmt = stmt.where(Item.title.ilike(f"%{q}%"))  # bound parameter: safe from SQL injection
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Item.id.desc()).limit(limit).offset(offset)).all()
    return list(rows), total


def get_for_user(db: Session, user: User, item_id: int) -> Item | None:
    item = db.get(Item, item_id)
    if item is None or (item.owner_id != user.id and not user.is_superuser):
        return None  # same response for "missing" and "not yours": do not leak existence
    return item


def create(db: Session, user: User, data: ItemCreate) -> Item:
    item = Item(**data.model_dump(), owner_id=user.id)
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def update(db: Session, item: Item, data: ItemUpdate) -> Item:
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(item, field, value)
    db.commit()
    db.refresh(item)
    return item


def delete(db: Session, item: Item) -> None:
    db.delete(item)
    db.commit()
