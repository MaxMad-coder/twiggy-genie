"""Delivery ETA = dish prep time + travel time.
Travel = Haversine great-circle km / AVG_DELIVERY_SPEED_KMPH (default 25 km/h, simulated courier average) * 60,
rounded up to whole minutes. For a multi-dish cart prep time is the MAX prep of its dishes (kitchen works in parallel)."""
import math
from ..core.config import get_settings

EARTH_KM = 6371.0088


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = p2 - p1, math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * EARTH_KM * math.asin(math.sqrt(a))


def travel_minutes(km: float) -> int:
    return math.ceil(km / get_settings().avg_delivery_speed_kmph * 60)


def eta_minutes(prep_minutes: int, km: float) -> int:
    return int(prep_minutes) + travel_minutes(km)
