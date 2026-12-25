import secrets
from datetime import datetime, timedelta, timezone
from sqlalchemy import select, update
from sqlalchemy.orm import Session
from ..core.config import get_settings
from ..core.errors import Conflict, DomainError, NotFound
from ..models import Cart, Order, OrderConfirmation, OrderItem, OrderStatusEvent, User, utcnow
from ..schemas.commerce import OrderItemOut, OrderOut, PreviewResult, StatusEvent
from . import cart as cartsvc
from . import eta as etasvc

STATUSES = ["PLACED", "ACCEPTED", "PREPARING", "OUT_FOR_DELIVERY", "DELIVERED"]
CANCELLABLE = {"PLACED", "ACCEPTED", "PREPARING"}
TERMINAL = {"DELIVERED", "CANCELLED"}


def _aware(dt: datetime) -> datetime:
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


# ---------------- preview ----------------
def preview_order(db: Session, user: User, budget: int | None = None) -> PreviewResult:
    s = get_settings()
    cart = cartsvc.get_or_create_cart(db, user, lock=True)
    b = cartsvc.effective_budget(user, budget)
    viol = cartsvc.compute_violations(user, cart, b)
    if viol:
        db.rollback()
        raise DomainError(viol[0]["code"], viol[0]["message"], violations=viol)
    view = cartsvc.build_view(user, cart, b)
    conf = OrderConfirmation(id="cf_" + secrets.token_urlsafe(24), user_id=user.id, cart_id=cart.id,
                             cart_hash=cartsvc.cart_hash(cart), total=view.total, budget=b,
                             requires_extra_confirmation=view.requires_extra_confirmation,
                             expires_at=utcnow() + timedelta(seconds=s.confirmation_ttl_seconds))
    db.add(conf)
    db.commit()
    msg = (f"Order total ₹{view.total} EXCEEDS the ₹{s.high_value_threshold} threshold. Show the user the full cart, "
           "get explicit approval, then call place_order with confirmation_id AND confirm_high_value=true."
           if view.requires_extra_confirmation else
           "Show the cart to the user. Only after explicit approval call place_order with this confirmation_id.")
    return PreviewResult(confirmation_id=conf.id, expires_at=conf.expires_at,
                         expires_in_seconds=s.confirmation_ttl_seconds, cart=view,
                         requires_extra_confirmation=view.requires_extra_confirmation, message=msg)


# ---------------- place ----------------
def place_order(db: Session, user: User, confirmation_id: str, confirm_high_value: bool = False) -> OrderOut:
    if not confirmation_id or not isinstance(confirmation_id, str):
        raise DomainError("confirmation_required", "a confirmation_id from preview_order is required")
    # Row lock serialises concurrent place_order calls on the same confirmation.
    conf = db.scalar(select(OrderConfirmation).where(OrderConfirmation.id == confirmation_id.strip()).with_for_update())
    if conf is None or conf.user_id != user.id:  # same answer for unknown and other-user's id: no existence leak
        db.rollback()
        raise NotFound("confirmation_not_found", "confirmation_id not found for this user")
    if conf.used_at is not None:
        db.rollback()
        raise Conflict("confirmation_already_used", "this confirmation was already used")
    if _aware(conf.expires_at) <= utcnow():
        db.rollback()
        raise DomainError("confirmation_expired", "confirmation expired; call preview_order again")
    cart = cartsvc.get_or_create_cart(db, user, lock=True)
    if cart.id != conf.cart_id or cartsvc.cart_hash(cart) != conf.cart_hash:
        db.rollback()
        raise Conflict("cart_modified", "cart changed since preview; call preview_order again")
    viol = cartsvc.compute_violations(user, cart, conf.budget)  # revalidate EVERYTHING at placement time
    if viol:
        db.rollback()
        raise DomainError(viol[0]["code"], viol[0]["message"], violations=viol)
    view = cartsvc.build_view(user, cart, conf.budget)
    if view.requires_extra_confirmation and not confirm_high_value:
        db.rollback()
        raise DomainError("extra_confirmation_required",
                          f"total ₹{view.total} exceeds ₹{view.high_value_threshold}; ask the user to explicitly approve, "
                          "then retry with confirm_high_value=true", total=view.total)
    # Atomic single-use consumption.
    res = db.execute(update(OrderConfirmation).where(OrderConfirmation.id == conf.id, OrderConfirmation.used_at.is_(None))
                     .values(used_at=utcnow()))
    if res.rowcount != 1:
        db.rollback()
        raise Conflict("confirmation_already_used", "this confirmation was already used")
    first = cart.items[0].dish.restaurant
    order = Order(user_id=user.id, restaurant_id=first.id, confirmation_id=conf.id, status="PLACED",
                  subtotal=view.subtotal, delivery_fee=view.delivery_fee, total=view.total,
                  eta_minutes=view.eta_minutes or 0, address=user.address, lat=user.lat, lng=user.lng)
    order.items = [OrderItem(dish_id=i.dish_id, name_snapshot=i.dish.name, unit_price=i.dish.price, quantity=i.quantity)
                   for i in cart.items]
    order.events = [OrderStatusEvent(status="PLACED")]
    db.add(order)
    cart.items.clear()
    cart.restaurant_id = None
    cart.version += 1
    db.commit()
    return _out(order, first.name)


# ---------------- tracking / simulation ----------------
def advance(order: Order, now: datetime | None = None) -> bool:
    """Persistent simulation: status is a pure function of (placed_at, now, step) so it survives restarts.
    PLACED -> ACCEPTED (+1 step) -> PREPARING (+2) -> OUT_FOR_DELIVERY (+3) -> DELIVERED (+4)."""
    if order.status in TERMINAL:
        return False
    now = now or utcnow()
    step = get_settings().simulator_step_seconds
    idx = min(int((now - _aware(order.placed_at)).total_seconds() // step), len(STATUSES) - 1)
    changed = False
    while STATUSES.index(order.status) < idx:
        nxt = STATUSES[STATUSES.index(order.status) + 1]
        order.status = nxt
        order.status_updated_at = now
        order.events.append(OrderStatusEvent(status=nxt, at=now))
        changed = True
    return changed


def tick_all(db: Session) -> int:
    n = 0
    for o in db.scalars(select(Order).where(Order.status.notin_(TERMINAL))).all():
        n += advance(o)
    db.commit()
    return n


def _out(o: Order, restaurant_name: str) -> OrderOut:
    elapsed = (utcnow() - _aware(o.placed_at)).total_seconds() / 60
    remaining = None if o.status in TERMINAL else max(0, round(o.eta_minutes - elapsed))
    return OrderOut(order_id=o.id, status=o.status, restaurant_id=o.restaurant_id, restaurant_name=restaurant_name,
                    items=[OrderItemOut(dish_id=i.dish_id, name=i.name_snapshot, quantity=i.quantity,
                                        unit_price=i.unit_price) for i in o.items],
                    subtotal=o.subtotal, delivery_fee=o.delivery_fee, total=o.total, eta_minutes=o.eta_minutes,
                    minutes_remaining=remaining, address=o.address, placed_at=o.placed_at,
                    history=[StatusEvent(status=e.status, at=e.at) for e in o.events],
                    can_cancel=o.status in CANCELLABLE)


def _owned(db: Session, user: User, order_id: int, lock=False) -> Order:
    q = select(Order).where(Order.id == order_id, Order.user_id == user.id)
    o = db.scalar(q.with_for_update() if lock else q)
    if not o:
        raise NotFound("order_not_found", f"no order {order_id} for this user")
    return o


def track_order(db: Session, user: User, order_id: int | None = None) -> OrderOut:
    if order_id is None:  # default: most recent order
        o = db.scalar(select(Order).where(Order.user_id == user.id).order_by(Order.id.desc()).limit(1))
        if not o:
            raise NotFound("order_not_found", "no orders yet")
    else:
        o = _owned(db, user, order_id)
    if advance(o):
        db.commit()
    return _out(o, o.restaurant.name if hasattr(o, "restaurant") and o.restaurant else _rname(db, o))


def _rname(db: Session, o: Order) -> str:
    from ..models import Restaurant
    return db.get(Restaurant, o.restaurant_id).name


def cancel_order(db: Session, user: User, order_id: int) -> OrderOut:
    o = _owned(db, user, order_id, lock=True)
    advance(o)
    if o.status == "CANCELLED":
        db.rollback()
        raise Conflict("already_cancelled", "order already cancelled")
    if o.status not in CANCELLABLE:
        db.commit()
        raise Conflict("cannot_cancel", f"order is {o.status} and can no longer be cancelled")
    o.status = "CANCELLED"
    o.cancelled_at = o.status_updated_at = utcnow()
    o.events.append(OrderStatusEvent(status="CANCELLED"))
    db.commit()
    return _out(o, _rname(db, o))


def list_orders(db: Session, user: User) -> list[OrderOut]:
    os_ = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.id.desc())).all()
    for o in os_:
        advance(o)
    db.commit()
    return [_out(o, _rname(db, o)) for o in os_]
