from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Dellivery NDR Rescue"
    environment: str = "development"
    eval_enabled: bool = False
    tms_base_url: str = "https://d2fx6o52qv8n2b.cloudfront.net"
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/dellivery"
    log_level: str = "INFO"
    app_encryption_key: str = ""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
