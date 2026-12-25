import secrets
import uuid
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session
from ..core.errors import Conflict, DomainError
from ..core.security import create_token, hash_password, verify_password
from ..models import User
from .vocab import CITY_CENTRES, norm_allergens, norm_city, norm_diet


def register(db: Session, *, email: str, password: str, diet="nonveg", allergens=None, city: str,
             address: str = "", lat: float | None = None, lng: float | None = None,
             default_budget: int | None = None, is_eval: bool = False) -> User:
    city = norm_city(city)
    clat, clng = CITY_CENTRES[city]
    if default_budget is not None and default_budget <= 0:
        raise DomainError("invalid_budget", "budget must be positive")
    u = User(email=email.strip().lower(), password_hash=hash_password(password), diet=norm_diet(diet),
             allergens=norm_allergens(allergens), city=city, address=address or f"{city} city centre",
             lat=clat if lat is None else lat, lng=clng if lng is None else lng,
             default_budget=default_budget, is_eval=is_eval)
    db.add(u)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise Conflict("email_taken", "email already registered")
    return u


def login(db: Session, email: str, password: str) -> tuple[User, str]:
    u = db.scalar(select(User).where(User.email == email.strip().lower()))
    if not u or not verify_password(password, u.password_hash):
        raise DomainError("invalid_credentials", "wrong email or password")
    return u, create_token(u.id)


def create_eval_user(db: Session, *, diet: str, allergens: list[str], city: str, budget: int | None) -> str:
    """Fresh user per call -> own cart/orders, isolated from every other evaluation run."""
    u = register(db, email=f"eval-{uuid.uuid4().hex}@eval.twiggy.local", password=secrets.token_urlsafe(24),
                 diet=diet, allergens=allergens, city=city, default_budget=budget, is_eval=True)
    return create_token(u.id)


def update_profile(db: Session, u: User, **fields) -> User:
    if fields.get("diet") is not None:
        u.diet = norm_diet(fields["diet"])
    if fields.get("allergens") is not None:
        u.allergens = norm_allergens(fields["allergens"])
    if fields.get("city") is not None:
        u.city = norm_city(fields["city"])
    for k in ("address", "lat", "lng"):
        if fields.get(k) is not None:
            setattr(u, k, fields[k])
    if "default_budget" in fields:
        b = fields["default_budget"]
        if b is not None and b <= 0:
            raise DomainError("invalid_budget", "budget must be positive")
        u.default_budget = b
    db.commit()
    return u
