from fastapi import APIRouter, Depends
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from ..core.db import get_db
from ..models import User
from ..schemas.commerce import AddToCartResult, CartView, OrderOut, PreviewResult
from ..services import cart as cartsvc
from ..services import orders as ordersvc
from .deps import current_user

router = APIRouter(prefix="/api", tags=["commerce"])


class AddIn(BaseModel):
    dish_id: str
    quantity: int = 1
    set_quantity: bool = False
    replace_cart: bool = False
    budget: int | None = Field(None, gt=0)


class PreviewIn(BaseModel):
    budget: int | None = Field(None, gt=0)


class PlaceIn(BaseModel):
    confirmation_id: str
    confirm_high_value: bool = False


@router.get("/cart", response_model=CartView)
def get_cart(budget: int | None = None, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return cartsvc.view_cart(db, u, budget)


@router.post("/cart/items", response_model=AddToCartResult)
def add_item(b: AddIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return cartsvc.add_to_cart(db, u, b.dish_id, b.quantity, set_quantity=b.set_quantity,
                               replace_cart=b.replace_cart, budget=b.budget)


@router.delete("/cart", response_model=CartView)
def clear(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return cartsvc.clear_cart(db, u)


@router.post("/orders/preview", response_model=PreviewResult)
def preview(b: PreviewIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return ordersvc.preview_order(db, u, b.budget)


@router.post("/orders", response_model=OrderOut, status_code=201)
def place(b: PlaceIn, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return ordersvc.place_order(db, u, b.confirmation_id, b.confirm_high_value)


@router.get("/orders", response_model=list[OrderOut])
def list_(u: User = Depends(current_user), db: Session = Depends(get_db)):
    return ordersvc.list_orders(db, u)


@router.get("/orders/{order_id}", response_model=OrderOut)
def track(order_id: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return ordersvc.track_order(db, u, order_id)


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
def cancel(order_id: int, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return ordersvc.cancel_order(db, u, order_id)
