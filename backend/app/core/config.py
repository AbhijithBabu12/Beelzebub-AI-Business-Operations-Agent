from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


# Project root directory
BASE_DIR = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    app_name: str = "Beelzebub"
    app_env: str = "development"
    database_url: str
    secret_key: str = "dev-insecure-secret-change-in-production-32bytes"
    access_token_expire_minutes: int = 120
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"

    llm_provider: str = "ollama"
    llm_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen2.5-coder:1.5b"
    llm_num_ctx: int = 2048
    llm_temperature: float = 0.0

    model_config = SettingsConfigDict(
        env_file=BASE_DIR / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_origins.split(",") if origin.strip()]

    @property
    def postgres_conninfo(self) -> str:
        """Convert SQLAlchemy psycopg URL into standard libpq URI for PostgresSaver."""
        return self.database_url.replace("postgresql+psycopg://", "postgresql://", 1)


settings = Settings()
