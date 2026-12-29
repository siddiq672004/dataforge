from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "DataForge"
    environment: str = "development"
    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/dataforge_db"

    batch_size: int = Field(default=1000, gt=0)
    max_retries: int = Field(default=3, ge=0)

    max_name_length: int = Field(default=200, gt=0)
    max_email_length: int = Field(default=320, gt=0)
    max_phone_length: int = Field(default=30, gt=0)
    max_company_length: int = Field(default=200, gt=0)

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


settings = Settings()
