import os
from pathlib import Path
from dotenv import dotenv_values
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import List, Tuple

# Load .env from project root (ai-executive-assistant/.env), not only backend/
_PROJECT_ROOT = Path(__file__).resolve().parents[3]
_ENV_FILE = _PROJECT_ROOT / ".env"
if not _ENV_FILE.exists():
    _ENV_FILE = Path(__file__).resolve().parents[2] / ".env"


class Settings(BaseSettings):
    # App
    APP_NAME: str = "AI Executive Assistant"
    APP_VERSION: str = "1.0.0"
    DEBUG: bool = False
    ENVIRONMENT: str = "development"
    SECRET_KEY: str = "change-this-in-production-super-secret-key"
    
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://postgres:password@localhost:5432/ai_assistant"
    DATABASE_POOL_SIZE: int = 10
    DATABASE_MAX_OVERFLOW: int = 20
    
    # Redis
    REDIS_URL: str = "redis://localhost:6379/0"
    CELERY_BROKER_URL: str = "redis://localhost:6379/1"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/2"
    
    # JWT
    JWT_SECRET_KEY: str = "jwt-super-secret-key-change-in-production"
    JWT_ALGORITHM: str = "HS256"
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 60
    JWT_REFRESH_TOKEN_EXPIRE_DAYS: int = 30
    
    # Google OAuth
    GOOGLE_CLIENT_ID: str = ""
    GOOGLE_CLIENT_SECRET: str = ""
    GOOGLE_REDIRECT_URI: str = "http://localhost:8000/api/auth/google/callback"
    GOOGLE_SCOPES: List[str] = [
        "openid",
        "https://www.googleapis.com/auth/userinfo.email",
        "https://www.googleapis.com/auth/userinfo.profile",
        "https://www.googleapis.com/auth/gmail.modify",
        "https://www.googleapis.com/auth/gmail.send",
        "https://www.googleapis.com/auth/calendar",
        "https://www.googleapis.com/auth/contacts",
        "https://www.googleapis.com/auth/drive.readonly",
    ]
    
    # AI Models
    GEMINI_API_KEY: str = ""
    OPENAI_API_KEY: str = ""
    PRIMARY_AI_MODEL: str = "gemini-2.0-flash"
    FALLBACK_AI_MODEL: str = "gemini-1.5-pro"
    OPENAI_MODEL: str = "gpt-4o-mini"
    
    # Twilio WhatsApp (legacy — kept for reference, replaced by Meta Cloud API)
    TWILIO_ACCOUNT_SID: str = ""
    TWILIO_AUTH_TOKEN: str = ""
    TWILIO_WHATSAPP_FROM: str = "whatsapp:+14155238886"  # Twilio sandbox

    # Meta WhatsApp Cloud API (official — no join code required for receivers)
    # Get these from: https://developers.facebook.com → Your App → WhatsApp → API Setup
    META_WA_PHONE_NUMBER_ID: str = ""   # e.g. "123456789012345"
    META_WA_ACCESS_TOKEN: str = ""      # System User permanent token

    # WhatsApp shared settings (used by both services)
    WHATSAPP_TO: str = ""  # Recipient number e.g. +919963178252
    WHATSAPP_PRIORITY_THRESHOLD: int = 90
    WHATSAPP_NO_RESPONSE_HOURS: int = 4
    
    # ChromaDB
    CHROMA_HOST: str = "localhost"
    CHROMA_PORT: int = 8001
    CHROMA_COLLECTION_NAME: str = "email_knowledge"
    
    # Agent Settings
    EMAIL_POLL_INTERVAL_SECONDS: int = 120
    REMINDER_CHECK_INTERVAL_SECONDS: int = 900
    BRIEFING_HOUR: int = 7  # 7 AM daily briefing
    BRIEFING_MINUTE: int = 0
    WEEKLY_REPORT_DAY: int = 0  # Monday
    
    # CORS — include common Vite dev ports (5173 may shift to 5174 if busy)
    CORS_ORIGINS: List[str] = [
        "http://localhost:5173",
        "http://localhost:5174",
        "http://localhost:5175",
        "http://127.0.0.1:5173",
        "http://127.0.0.1:5174",
        "http://localhost:3000",
        "http://localhost:80",
    ]
    
    # Frontend URL (must match the port Vite is running on for OAuth redirect)
    FRONTEND_URL: str = "http://localhost:5173"

    model_config = SettingsConfigDict(
        env_file=str(_ENV_FILE),
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore",
    )


settings = Settings()


def get_google_oauth_credentials() -> Tuple[str, str]:
    """
    Return Google OAuth credentials, re-reading .env so edits apply without
    restarting uvicorn (Settings is cached at import time).
    """
    file_env = dotenv_values(_ENV_FILE) if _ENV_FILE.exists() else {}
    client_id = (
        os.environ.get("GOOGLE_CLIENT_ID")
        or file_env.get("GOOGLE_CLIENT_ID")
        or settings.GOOGLE_CLIENT_ID
        or ""
    ).strip()
    client_secret = (
        os.environ.get("GOOGLE_CLIENT_SECRET")
        or file_env.get("GOOGLE_CLIENT_SECRET")
        or settings.GOOGLE_CLIENT_SECRET
        or ""
    ).strip()
    return client_id, client_secret


def is_google_oauth_configured() -> bool:
    """True when real Google OAuth credentials are set (not placeholders)."""
    client_id, client_secret = get_google_oauth_credentials()
    if not client_id or not client_secret:
        return False
    placeholders = ("your-google-client-id", "your-google-client-secret", "changeme")
    return not any(p in client_id.lower() or p in client_secret.lower() for p in placeholders)
