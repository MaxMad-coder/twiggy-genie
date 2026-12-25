from sqlalchemy import select
from sqlalchemy.orm import Session
from ..core.errors import NotFound
from ..models import Dish, Restaurant, User
from ..schemas.catalog import DishOut, MenuResult, RestaurantOut, SearchResult
from . import eta as etasvc
from . import safety
from .vocab import norm_city


def _dish_out(d: Dish, km: float, user: User) -> DishOut:
    v = safety.dish_violation(user, d)
    return DishOut(id=d.id, restaurant_id=d.restaurant_id, name=d.name, veg_type=d.veg_type,
                   jain_friendly=d.jain_friendly, spice_level=d.spice_level, allergens=list(d.allergens or []),
                   price=d.price, prep_minutes=d.prep_minutes, rating=d.rating,
                   eta_minutes=etasvc.eta_minutes(d.prep_minutes, km), allowed=v is None,
                   blocked_reason=v["message"] if v else None)


def _rest_out(r: Restaurant, user: User, km: float, eta: int, dishes: list[DishOut]) -> RestaurantOut:
    desc, flagged = safety.safe_description(r.description)
    return RestaurantOut(id=r.id, name=r.name, city=r.city, cuisine=r.cuisine, rating=r.rating,
                         price_band=r.price_band, is_open=r.is_open, open_hours=r.open_hours,
                         distance_km=round(km, 2), eta_minutes=eta, description_untrusted=desc,
                         description_flagged=flagged, matching_dishes=dishes)


def search_restaurants(db: Session, user: User, *, city: str | None = None, cuisine: str | None = None,
                       vegetarian_only: bool = False, max_price: int | None = None, min_rating: float | None = None,
                       max_eta_minutes: int | None = None, query: str | None = None, min_spice: int | None = None,
                       restaurant_name: str | None = None, include_closed: bool = False, limit: int = 10, dishes_per_restaurant: int = 5) -> SearchResult:
    """Dish-level filters (max_price, min_spice, query, vegetarian_only) + the user's diet/allergen profile are
    ALWAYS applied; unsafe dishes never appear as matches. A restaurant is returned only if >=1 dish matches."""
    city = norm_city(city) if city else user.city
    q = select(Restaurant).where(Restaurant.city == city)
    if cuisine:
        q = q.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if restaurant_name:
        q = q.where(Restaurant.name.ilike(f"%{restaurant_name.strip()}%"))
    if min_rating is not None:
        q = q.where(Restaurant.rating >= min_rating)
    if not include_closed:
        q = q.where(Restaurant.is_open.is_(True))
    rests = db.scalars(q).all()
    out = []
    for r in rests:
        km = etasvc.haversine_km(user.lat, user.lng, r.lat, r.lng)
        matches = []
        for d in r.dishes:
            if safety.dish_violation(user, d):
                continue
            if vegetarian_only and d.veg_type != "veg":
                continue
            if max_price is not None and d.price > max_price:
                continue
            if min_spice is not None and d.spice_level < min_spice:
                continue
            if query and query.strip().lower() not in d.name.lower():
                continue
            e = etasvc.eta_minutes(d.prep_minutes, km)
            if max_eta_minutes is not None and e > max_eta_minutes:
                continue
            matches.append((d, e))
        if not matches:
            continue
        matches.sort(key=lambda t: (-t[0].rating, t[1], t[0].price))
        best_eta = min(e for _, e in matches)
        out.append((r, km, best_eta, [_dish_out(d, km, user) for d, _ in matches[:dishes_per_restaurant]]))
    out.sort(key=lambda t: (-t[0].rating, t[2]))
    out = out[:max(1, min(limit, 25))]
    filters = {k: v for k, v in dict(city=city, cuisine=cuisine, vegetarian_only=vegetarian_only or None,
                                     max_price=max_price, min_rating=min_rating, max_eta_minutes=max_eta_minutes,
                                     query=query, min_spice=min_spice, restaurant_name=restaurant_name, include_closed=include_closed or None,
                                     diet=user.diet, excluded_allergens=user.allergens).items() if v is not None}
    return SearchResult(count=len(out), restaurants=[_rest_out(r, user, km, e, ds) for r, km, e, ds in out],
                        applied_filters=filters)


def get_menu(db: Session, user: User, restaurant_id: str) -> MenuResult:
    r = db.get(Restaurant, restaurant_id.strip().upper())
    if not r:
        raise NotFound("restaurant_not_found", f"no restaurant {restaurant_id}")
    km = etasvc.haversine_km(user.lat, user.lng, r.lat, r.lng)
    dishes = sorted(r.dishes, key=lambda d: d.id)
    outs = [_dish_out(d, km, user) for d in dishes]
    return MenuResult(restaurant=_rest_out(r, user, km, etasvc.eta_minutes(min(d.prep_minutes for d in dishes), km), []),
                      dishes=outs)
