"""Application settings for DischargeBridge BD.

Environment-driven configuration (pydantic-settings). Secrets are read from
`.env` / process environment only — never from frontend code.
"""

from functools import lru_cache

from pydantic import model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_SECRET_KEY = "change-this-to-a-secure-random-value"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore", case_sensitive=False)

    # --- Application ---
    APP_ENV: str = "development"
    APP_NAME: str = "DischargeBridge BD"
    API_PREFIX: str = "/api/v1"

    # --- Database ---
    DATABASE_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/dischargebridge"
    DB_POOL_SIZE: int = 5
    DB_MAX_OVERFLOW: int = 10
    DB_POOL_RECYCLE_SECONDS: int = 1800

    # --- Security ---
    SECRET_KEY: str = DEFAULT_SECRET_KEY
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    REFRESH_TOKEN_EXPIRE_DAYS: int = 14
    ALLOWED_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    AUTH_RATE_LIMIT_PER_MINUTE: int = 10
    API_RATE_LIMIT_PER_MINUTE: int = 120

    # --- Document storage ---
    DOCUMENT_STORAGE_PATH: str = "./storage/documents"
    MAX_UPLOAD_MB: int = 10

    # --- AI (any OpenAI-compatible provider, server-side only) ---
    # AI_API_KEY is the preferred name; GROQ_API_KEY is kept as a legacy alias.
    AI_API_KEY: str = ""
    GROQ_API_KEY: str = ""
    AI_MODEL: str = "openai/gpt-oss-120b"
    AI_API_BASE_URL: str = "https://api.groq.com/openai/v1"
    AI_TIMEOUT_SECONDS: float = 30.0
    AI_MAX_INPUT_CHARS: int = 12000
    AI_MAX_OUTPUT_TOKENS: int = 2048
    AI_RATE_LIMIT_PER_MINUTE: int = 6
    AI_MAX_RETRIES: int = 2

    # --- DxGPT (clinical differential-diagnosis support, professionals only) ---
    DXGPT_API_BASE_URL: str = "https://dxgpt-apim.azure-api.net"
    DXGPT_API_KEY: str = ""
    DXGPT_TIMEOUT_SECONDS: float = 90.0

    # --- Gemini (discharge document scanning, server-side only) ---
    GEMINI_API_KEY: str = ""
    GEMINI_MODEL: str = "gemini-3.8-flash"
    GEMINI_TIMEOUT_SECONDS: float = 120.0

    # --- Notifications (optional integrations) ---
    SMTP_HOST: str = ""
    SMTP_PORT: int = 587
    SMTP_USER: str = ""
    SMTP_PASSWORD: str = ""
    NOTIFICATION_EMAIL_FROM: str = ""

    BACKUP_DIR: str = "./backups"

    # --- Background reminder loop (medication / follow-up nudges) ---
    REMINDERS_ENABLED: bool = False
    REMINDER_TICK_SECONDS: int = 60

    @property
    def allowed_origins_list(self) -> list[str]:
        return [o.strip() for o in self.ALLOWED_ORIGINS.split(",") if o.strip() and o.strip() != "*"]

    @property
    def ai_api_key(self) -> str:
        """The configured provider key (AI_API_KEY, or the legacy GROQ_API_KEY)."""
        return (self.AI_API_KEY or self.GROQ_API_KEY).strip()

    @property
    def ai_configured(self) -> bool:
        return bool(self.ai_api_key)

    @property
    def gemini_configured(self) -> bool:
        return bool(self.GEMINI_API_KEY.strip())

    @property
    def max_upload_bytes(self) -> int:
        return int(self.MAX_UPLOAD_MB * 1024 * 1024)

    @model_validator(mode="after")
    def _require_secure_secret_in_production(self) -> "Settings":
        if self.APP_ENV == "production" and (
            not self.SECRET_KEY or self.SECRET_KEY == DEFAULT_SECRET_KEY
        ):
            raise ValueError("SECRET_KEY must be set to a secure, unique value when APP_ENV=production")
        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
