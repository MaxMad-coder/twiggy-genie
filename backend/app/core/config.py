from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=str(ROOT / ".env"), extra="ignore")

    database_url: str = "postgresql+psycopg2://twiggy:twiggy@localhost:5432/twiggy"
    jwt_secret: str = "dev-insecure-change-me"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 1440
    avg_delivery_speed_kmph: float = 25.0  # documented simulated average courier speed
    delivery_fee: int = 0  # kept 0: total == item subtotal, so budget/₹2000 checks are unambiguous
    high_value_threshold: int = 2000
    confirmation_ttl_seconds: int = 600
    simulator_step_seconds: int = 20
    gemini_api_key: str = ""
    gemini_model: str = "gemini-2.5-flash"
    cors_origins: str = "http://localhost:5173"
    data_dir: str = str(ROOT / "backend" / "data")


@lru_cache
def get_settings() -> Settings:
    return Settings()
