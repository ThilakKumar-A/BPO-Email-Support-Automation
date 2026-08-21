from functools import lru_cache
from typing import Optional

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    google_client_id: str = Field(alias="GOOGLE_CLIENT_ID")
    google_client_secret: str = Field(alias="GOOGLE_CLIENT_SECRET")
    google_refresh_token: str = Field(alias="GOOGLE_REFRESH_TOKEN")
    google_token_uri: str = Field(
        default="https://oauth2.googleapis.com/token",
        alias="GOOGLE_TOKEN_URI",
    )
    gmail_user_id: str = Field(default="me", alias="GMAIL_USER_ID")
    support_inbox_email: Optional[str] = Field(default=None, alias="SUPPORT_INBOX_EMAIL")

    # OpenRouter API key - 429 errors occur when rate limits are exceeded:
    # - Too many requests per minute/hour for your API key tier
    # - Free tier has strict limits (e.g., 20 requests/minute, 200 requests/day)
    # - Paid tiers have higher but still finite limits
    # Solution: Implement exponential backoff, reduce request frequency, or upgrade plan
    openrouter_api_key: str = Field(alias="OPENROUTER_API_KEY")
    openrouter_model: str = Field(default="openai/gpt-4o-mini", alias="OPENROUTER_MODEL")
    openrouter_embedding_model: str = Field(
        default="nvidia/llama-nemotron-embed-vl-1b-v2:free",
        alias="OPENROUTER_EMBEDDING_MODEL",
    )
    openrouter_base_url: str = Field(
        default="https://openrouter.ai/api/v1",
        alias="OPENROUTER_BASE_URL",
    )
    openrouter_site_url: Optional[str] = Field(default=None, alias="OPENROUTER_SITE_URL")
    openrouter_app_name: Optional[str] = Field(default=None, alias="OPENROUTER_APP_NAME")
    openrouter_max_retries: int = Field(default=3, ge=1, le=10, alias="OPENROUTER_MAX_RETRIES")
    openrouter_retry_backoff_seconds: float = Field(
        default=1.0,
        ge=0.1,
        le=30.0,
        alias="OPENROUTER_RETRY_BACKOFF_SECONDS",
    )

    supabase_url: str = Field(alias="SUPABASE_URL")
    supabase_service_role_key: str = Field(alias="SUPABASE_SERVICE_ROLE_KEY")
    agent_confidence_threshold: float = Field(default=0.85, alias="AGENT_CONFIDENCE_THRESHOLD")
    agent_auto_reply_enabled: bool = Field(default=False, alias="AGENT_AUTO_REPLY_ENABLED")
    agent_llm_parse_retries: int = Field(default=2, ge=1, le=5, alias="AGENT_LLM_PARSE_RETRIES")
    crm_webhook_url: Optional[str] = Field(default=None, alias="CRM_WEBHOOK_URL")
    email_monitoring_enabled: bool = Field(default=True, alias="EMAIL_MONITORING_ENABLED")
    email_poll_interval_seconds: int = Field(default=30, ge=10, le=300, alias="EMAIL_POLL_INTERVAL_SECONDS")
    
    # IMAP/SMTP alternative to OAuth
    gmail_use_imap: bool = Field(default=False, alias="GMAIL_USE_IMAP")
    gmail_imap_server: str = Field(default="imap.gmail.com", alias="GMAIL_IMAP_SERVER")
    gmail_imap_port: int = Field(default=993, alias="GMAIL_IMAP_PORT")
    gmail_smtp_server: str = Field(default="smtp.gmail.com", alias="GMAIL_SMTP_SERVER")
    gmail_smtp_port: int = Field(default=587, alias="GMAIL_SMTP_PORT")
    gmail_app_password: Optional[str] = Field(default=None, alias="GMAIL_APP_PASSWORD")

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
