from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "dev"
    database_url: str = Field(..., min_length=1)
    jwt_secret: str = Field(..., min_length=16)
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 43200
    dev_otp_code: str | None = None

    public_base_url: str = "http://localhost:8000"
    family_link_base_url: str = "http://localhost:8000/v1/public/trips"

    sync_max_batch_size: int = 200
    sync_future_skew_seconds: int = 600
    rate_limit_push_per_minute: int = 30

    overdue_check_interval_seconds: int = 60
    static_packs_dir: str = "static/packs"
    static_media_dir: str = "static/media"
    max_photo_bytes: int = 5 * 1024 * 1024  # 5 MB


@lru_cache
def get_settings() -> Settings:
    return Settings()  # type: ignore[call-arg]
