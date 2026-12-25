import hashlib
import json
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..core.config import get_settings
from ..core.errors import DomainError, NotFound
from ..models import Cart, CartItem, Dish, Restaurant, User
from ..schemas.commerce import AddToCartResult, CartLine, CartView
from . import eta as etasvc
from . import safety

MAX_QTY_PER_LINE = 50


def get_or_create_cart(db: Session, user: User, lock: bool = False) -> Cart:
    q = select(Cart).where(Cart.user_id == user.id)
    if lock:
        q = q.with_for_update()
    cart = db.scalar(q)
    if not cart:
        cart = Cart(user_id=user.id, version=0)
        db.add(cart)
        db.flush()
    return cart


def effective_budget(user: User, request_budget: int | None) -> int | None:
    if request_budget is not None:
        if request_budget <= 0:
            raise DomainError("invalid_budget", "budget must be positive")
        return request_budget  # request-specific budget overrides default
    return user.default_budget


def cart_hash(cart: Cart) -> str:
    payload = {"u": cart.user_id, "r": cart.restaurant_id,
               "i": sorted((i.dish_id, i.quantity, i.dish.price) for i in cart.items)}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


def compute_violations(user: User, cart: Cart, budget: int | None) -> list[dict]:
    """Full re-validation. Called by view, preview AND place — never trust earlier state."""
    s = get_settings()
    v: list[dict] = []
    if not cart.items:
        return [{"code": "cart_empty", "message": "cart is empty"}]
    rest = cart.items[0].dish.restaurant
    if not rest.is_open:
        v.append({"code": "restaurant_closed", "message": f"{rest.name} is closed and cannot accept orders"})
    for i in cart.items:
        if i.dish.restaurant_id != cart.restaurant_id:
            v.append({"code": "mixed_restaurants", "message": "cart holds dishes from several restaurants"})
        dv = safety.dish_violation(user, i.dish)
        if dv:
            v.append({**dv, "dish_id": i.dish_id})
    subtotal = sum(i.quantity * i.dish.price for i in cart.items)
    total = subtotal + s.delivery_fee
    if budget is not None and total > budget:
        v.append({"code": "budget_exceeded", "message": f"total ₹{total} exceeds budget ₹{budget}"})
    return v


def build_view(user: User, cart: Cart, budget: int | None = None) -> CartView:
    s = get_settings()
    budget = effective_budget(user, budget)
    items = sorted(cart.items, key=lambda i: i.dish_id)
    lines = [CartLine(dish_id=i.dish_id, name=i.dish.name, quantity=i.quantity, unit_price=i.dish.price,
                      line_total=i.quantity * i.dish.price, veg_type=i.dish.veg_type,
                      allergens=list(i.dish.allergens or []), prep_minutes=i.dish.prep_minutes) for i in items]
    subtotal = sum(l.line_total for l in lines)
    total = subtotal + (s.delivery_fee if lines else 0)
    rest = items[0].dish.restaurant if items else None
    eta = None
    if rest:
        km = etasvc.haversine_km(user.lat, user.lng, rest.lat, rest.lng)
        eta = etasvc.eta_minutes(max(l.prep_minutes for l in lines), km)
    viol = compute_violations(user, cart, budget) if lines else []
    return CartView(cart_id=cart.id, version=cart.version, restaurant_id=rest.id if rest else None,
                    restaurant_name=rest.name if rest else None, restaurant_open=rest.is_open if rest else None,
                    items=lines, subtotal=subtotal, delivery_fee=s.delivery_fee if lines else 0, total=total,
                    eta_minutes=eta, effective_budget=budget,
                    over_budget=budget is not None and total > budget,
                    requires_extra_confirmation=total > s.high_value_threshold,
                    high_value_threshold=s.high_value_threshold, violations=viol)


def view_cart(db: Session, user: User, budget: int | None = None) -> CartView:
    cart = get_or_create_cart(db, user)
    db.commit()
    return build_view(user, cart, budget)


def _touch(cart: Cart) -> None:
    cart.version += 1


def add_to_cart(db: Session, user: User, dish_id: str, quantity: int = 1, *, set_quantity: bool = False,
                replace_cart: bool = False, budget: int | None = None) -> AddToCartResult:
    """quantity is an increment by default; set_quantity=True makes it absolute (0 removes the line).
    Unsafe dishes (diet/allergen), closed restaurants and over-budget carts are rejected BEFORE changing the cart."""
    if not isinstance(quantity, int) or quantity < 0 or quantity > MAX_QTY_PER_LINE or (quantity == 0 and not set_quantity):
        raise DomainError("invalid_quantity", f"quantity must be 1..{MAX_QTY_PER_LINE} (0 only with set_quantity)")
    cart = get_or_create_cart(db, user, lock=True)
    line = next((i for i in cart.items if i.dish_id == dish_id.strip().upper()), None)
    dish = db.get(Dish, dish_id.strip().upper())
    if not dish:
        raise NotFound("dish_not_found", f"no dish {dish_id}")
    if set_quantity and quantity == 0:
        if line:
            cart.items.remove(line)
            if not cart.items:
                cart.restaurant_id = None
            _touch(cart)
            db.commit()
        return AddToCartResult(added_dish=None, cart=build_view(user, cart, budget))
    safety.assert_dish_safe(user, dish)
    if not dish.restaurant.is_open:
        raise DomainError("restaurant_closed", f"{dish.restaurant.name} is closed and cannot accept orders",
                          restaurant_id=dish.restaurant_id)
    if cart.items and cart.restaurant_id != dish.restaurant_id:
        if not replace_cart:
            raise DomainError("cart_restaurant_mismatch",
                              "cart already has items from another restaurant; ask the user, then retry with replace_cart=true",
                              cart_restaurant_id=cart.restaurant_id)
        cart.items.clear()
        db.flush()
        line = None
    new_qty = quantity if set_quantity else (line.quantity + quantity if line else quantity)
    if new_qty > MAX_QTY_PER_LINE:
        raise DomainError("invalid_quantity", f"max {MAX_QTY_PER_LINE} per dish")
    b = effective_budget(user, budget)
    other = sum(i.quantity * i.dish.price for i in cart.items if i.dish_id != dish.id)
    new_total = other + new_qty * dish.price + get_settings().delivery_fee
    if b is not None and new_total > b:
        raise DomainError("budget_exceeded", f"adding this makes the total ₹{new_total}, above budget ₹{b}",
                          total=new_total, budget=b)
    if line:
        line.quantity = new_qty
    else:
        cart.items.append(CartItem(dish_id=dish.id, quantity=new_qty))
    cart.restaurant_id = dish.restaurant_id
    _touch(cart)
    db.commit()
    db.refresh(cart)
    return AddToCartResult(added_dish=dish.id, cart=build_view(user, cart, budget))


def clear_cart(db: Session, user: User) -> CartView:
    cart = get_or_create_cart(db, user, lock=True)
    cart.items.clear()
    cart.restaurant_id = None
    _touch(cart)
    db.commit()
    return build_view(user, cart)
