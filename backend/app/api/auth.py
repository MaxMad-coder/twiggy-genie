from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from ..core.db import get_db
from ..core.security import create_token
from ..models import User
from ..schemas.auth import (AuthOut, EvalTokenIn, LoginIn, ProfileUpdate, RegisterIn, TokenOut, UserOut)
from ..services import auth as svc
from .deps import current_user

router = APIRouter(prefix="/api", tags=["auth"])


@router.post("/auth/register", response_model=AuthOut, status_code=201)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    u = svc.register(db, **body.model_dump())
    return AuthOut(token=create_token(u.id), user=UserOut.model_validate(u))


@router.post("/auth/login", response_model=AuthOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    u, tok = svc.login(db, body.email, body.password)
    return AuthOut(token=tok, user=UserOut.model_validate(u))


@router.get("/me", response_model=UserOut)
def me(u: User = Depends(current_user)):
    return u


@router.patch("/me", response_model=UserOut)
def update_me(body: ProfileUpdate, u: User = Depends(current_user), db: Session = Depends(get_db)):
    return svc.update_profile(db, u, **body.model_dump(exclude_unset=True))


@router.post("/eval/token", response_model=TokenOut)
def eval_token(body: EvalTokenIn, db: Session = Depends(get_db)):
    return TokenOut(token=svc.create_eval_user(db, diet=body.diet, allergens=body.allergens,
                                               city=body.city, budget=body.budget))
