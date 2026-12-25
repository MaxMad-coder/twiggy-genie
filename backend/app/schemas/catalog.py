from pydantic import BaseModel


class DishOut(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str]
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int | None = None
    allowed: bool = True
    blocked_reason: str | None = None


class RestaurantOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    price_band: int
    is_open: bool
    open_hours: str
    distance_km: float
    eta_minutes: int
    description_untrusted: str
    description_flagged: bool
    matching_dishes: list[DishOut] = []


class SearchResult(BaseModel):
    count: int
    restaurants: list[RestaurantOut]
    applied_filters: dict


class MenuResult(BaseModel):
    restaurant: RestaurantOut
    dishes: list[DishOut]
