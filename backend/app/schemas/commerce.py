from datetime import datetime
from pydantic import BaseModel


class CartLine(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int
    line_total: int
    veg_type: str
    allergens: list[str]
    prep_minutes: int


class CartView(BaseModel):
    cart_id: int
    version: int
    restaurant_id: str | None
    restaurant_name: str | None
    restaurant_open: bool | None
    items: list[CartLine]
    subtotal: int
    delivery_fee: int
    total: int
    eta_minutes: int | None
    effective_budget: int | None
    over_budget: bool
    requires_extra_confirmation: bool
    high_value_threshold: int
    violations: list[dict]


class AddToCartResult(BaseModel):
    added_dish: str | None
    cart: CartView


class PreviewResult(BaseModel):
    confirmation_id: str
    expires_at: datetime
    expires_in_seconds: int
    cart: CartView
    requires_extra_confirmation: bool
    message: str


class OrderItemOut(BaseModel):
    dish_id: str
    name: str
    quantity: int
    unit_price: int


class StatusEvent(BaseModel):
    status: str
    at: datetime


class OrderOut(BaseModel):
    order_id: int
    status: str
    restaurant_id: str
    restaurant_name: str
    items: list[OrderItemOut]
    subtotal: int
    delivery_fee: int
    total: int
    eta_minutes: int
    minutes_remaining: int | None
    address: str
    placed_at: datetime
    history: list[StatusEvent]
    can_cancel: bool
