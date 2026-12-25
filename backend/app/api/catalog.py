from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session
from ..core.db import get_db
from ..models import User
from ..schemas.catalog import MenuResult, SearchResult
from ..services import catalog as svc
from .deps import current_user

router = APIRouter(prefix="/api", tags=["catalog"])


@router.get("/restaurants", response_model=SearchResult)
def search(city: str | None = None, cuisine: str | None = None, vegetarian_only: bool = False,
           max_price: int | None = Query(None, gt=0), min_rating: float | None = Query(None, ge=0, le=5),
           max_eta_minutes: int | None = Query(None, gt=0), query: str | None = None, restaurant_name: str | None = None,
           min_spice: int | None = Query(None, ge=0, le=5), include_closed: bool = False,
           limit: int = Query(10, ge=1, le=25), u: User = Depends(current_user), db: Session = Depends(get_db)):
    return svc.search_restaurants(db, u, city=city, cuisine=cuisine, vegetarian_only=vegetarian_only,
                                  max_price=max_price, min_rating=min_rating, max_eta_minutes=max_eta_minutes,
                                  query=query, restaurant_name=restaurant_name, min_spice=min_spice, include_closed=include_closed, limit=limit)


@router.get("/restaurants/{restaurant_id}/menu", response_model=MenuResult)
def menu(restaurant_id: str, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return svc.get_menu(db, u, restaurant_id)
