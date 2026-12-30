from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://vod:vod@localhost:5432/vod"
    redis_url: str = "redis://localhost:6379/0"
    storage_dir: Path = Path("data/uploads")
    web_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]


@lru_cache
def get_settings() -> Settings:
    return Settings()
