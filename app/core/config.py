from functools import lru_cache

from pydantic import Field, ValidationError, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Required: the app refuses to start without these.
    database_url: str = Field(..., alias="DATABASE_URL")
    jwt_secret_key: str = Field(..., alias="JWT_SECRET_KEY")

    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = Field(60, alias="JWT_EXPIRE_MINUTES", gt=0)
    environment: str = Field("development", alias="ENVIRONMENT")
    log_level: str = Field("INFO", alias="LOG_LEVEL")
    frontend_dist: str = Field("frontend/dist", alias="FRONTEND_DIST")

    # Needed only by the AI phases; validated where used.
    gemini_api_key: str | None = Field(None, alias="GEMINI_API_KEY")
    gemini_model: str = Field("gemini-2.5-flash", alias="GEMINI_MODEL")
    hf_token: str | None = Field(None, alias="HF_TOKEN")
    embedding_model: str = Field("google/embeddinggemma-300m", alias="EMBEDDING_MODEL")
    # "api" = Hugging Face Inference API (needs HF_TOKEN); "local" = sentence-transformers on this machine.
    embedding_backend: str = Field("api", alias="EMBEDDING_BACKEND")

    @field_validator("jwt_secret_key")
    @classmethod
    def _secret_strong_enough(cls, v: str) -> str:
        if len(v) < 32:
            raise ValueError("JWT_SECRET_KEY must be at least 32 characters")
        return v

    @field_validator("database_url", mode="before")
    @classmethod
    def _normalise_scheme(cls, v):
        """Hosts such as Render/Heroku hand out postgres:// or postgresql:// URLs; the app needs the asyncpg driver."""
        if isinstance(v, str):
            for prefix in ("postgres://", "postgresql://"):
                if v.startswith(prefix):
                    return "postgresql+asyncpg://" + v[len(prefix):]
        return v

    @field_validator("database_url")
    @classmethod
    def _async_driver(cls, v: str) -> str:
        if not v.startswith("postgresql+asyncpg://"):
            raise ValueError("DATABASE_URL must use the postgresql+asyncpg:// scheme")
        return v


class ConfigurationError(RuntimeError):
    pass


@lru_cache
def get_settings() -> Settings:
    try:
        return Settings()  # type: ignore[call-arg]
    except ValidationError as exc:
        problems = "; ".join(
            f"{'.'.join(str(p) for p in e['loc'])}: {e['msg']}" for e in exc.errors()
        )
        raise ConfigurationError(
            f"Invalid or missing configuration ({problems}). "
            "Copy .env.example to .env and fill in the required values."
        ) from None
