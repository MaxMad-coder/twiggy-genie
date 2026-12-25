from pydantic import BaseModel, Field


class RegisterIn(BaseModel):
    email: str = Field(pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(min_length=8, max_length=128)
    diet: str = "nonveg"
    allergens: list[str] = []
    city: str
    address: str = ""
    lat: float | None = None
    lng: float | None = None
    default_budget: int | None = None


class LoginIn(BaseModel):
    email: str
    password: str


class ProfileUpdate(BaseModel):
    diet: str | None = None
    allergens: list[str] | None = None
    city: str | None = None
    address: str | None = None
    lat: float | None = None
    lng: float | None = None
    default_budget: int | None = None


class UserOut(BaseModel):
    id: int
    email: str
    diet: str
    allergens: list[str]
    city: str
    address: str
    lat: float
    lng: float
    default_budget: int | None
    model_config = {"from_attributes": True}


class TokenOut(BaseModel):
    token: str


class AuthOut(BaseModel):
    token: str
    user: UserOut


class EvalTokenIn(BaseModel):
    diet: str = "nonveg"
    allergens: list[str] = []
    city: str
    budget: int | None = None
