from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Response, status

from app.api.deps import CurrentUser, SessionDep
from app.schemas.item import ItemCreate, ItemPage, ItemPublic, ItemUpdate
from app.services import items

router = APIRouter(prefix="/items", tags=["items"])

NOT_FOUND = HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Item not found")


@router.get("", response_model=ItemPage)
def list_items(
    user: CurrentUser,
    db: SessionDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    offset: Annotated[int, Query(ge=0)] = 0,
    q: Annotated[str | None, Query(max_length=100, description="Filter by title")] = None,
):
    rows, total = items.list_for_user(db, user, limit=limit, offset=offset, q=q)
    return ItemPage(items=rows, total=total, limit=limit, offset=offset)


@router.post("", response_model=ItemPublic, status_code=status.HTTP_201_CREATED)
def create_item(data: ItemCreate, user: CurrentUser, db: SessionDep):
    return items.create(db, user, data)


@router.get("/{item_id}", response_model=ItemPublic)
def read_item(item_id: int, user: CurrentUser, db: SessionDep):
    item = items.get_for_user(db, user, item_id)
    if item is None:
        raise NOT_FOUND
    return item


@router.patch("/{item_id}", response_model=ItemPublic)
def update_item(item_id: int, data: ItemUpdate, user: CurrentUser, db: SessionDep):
    item = items.get_for_user(db, user, item_id)
    if item is None:
        raise NOT_FOUND
    return items.update(db, item, data)


@router.delete("/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_item(item_id: int, user: CurrentUser, db: SessionDep) -> Response:
    item = items.get_for_user(db, user, item_id)
    if item is None:
        raise NOT_FOUND
    items.delete(db, item)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
