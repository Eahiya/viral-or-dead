from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings

MIN_PASSWORD = 12


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://vod:vod@localhost:5432/vod"
    redis_url: str = "redis://localhost:6379/0"
    storage_dir: Path = Path("data/uploads")
    anthropic_api_key: SecretStr = SecretStr("")
    """Only the worker gets this. Without it, fixes come from fixed rules."""
    anthropic_model: str = ""
    app_password: SecretStr = SecretStr("")
    """Turns on the login and the rate limits. Empty for a copy only this computer can reach."""
    s3_bucket: str = ""
    """Keep videos in this S3-compatible bucket, not a folder. boto3 reads the AWS_ variables."""
    s3_endpoint_url: str = ""
    web_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]

    @field_validator("app_password")
    @classmethod
    def long_enough(cls, value: SecretStr) -> SecretStr:
        if 0 < len(value.get_secret_value()) < MIN_PASSWORD:
            raise ValueError(f"APP_PASSWORD needs at least {MIN_PASSWORD} characters")
        return value


@lru_cache
def get_settings() -> Settings:
    return Settings()
