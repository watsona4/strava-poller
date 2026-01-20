"""Configuration management using pydantic-settings."""

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables."""

    model_config = SettingsConfigDict(
        env_prefix="STRAVA_",
        env_file=".env",
        env_file_encoding="utf-8",
    )

    # Strava OAuth2 credentials
    client_id: str = Field(description="Strava API client ID")
    client_secret: str = Field(description="Strava API client secret")
    refresh_token: str = Field(
        default="",
        description="Initial refresh token (will be updated automatically)",
    )

    # Home Assistant webhook
    ha_url: str = Field(
        default="http://homeassistant:8123",
        description="Home Assistant base URL",
    )
    ha_webhook_id: str = Field(description="Webhook ID configured in Home Assistant")
    ha_token: str = Field(
        default="",
        description="Home Assistant long-lived access token (optional)",
    )

    # Polling intervals (seconds)
    activities_interval: int = Field(
        default=900,
        description="Activities poll interval (seconds), default 15 min",
    )
    photos_enabled: bool = Field(
        default=True,
        description="Whether to fetch photos for latest activity",
    )

    # Token refresh margin (seconds before expiry to refresh)
    token_refresh_margin: int = Field(
        default=300,
        description="Refresh tokens this many seconds before expiry",
    )

    # Token storage path
    token_file: str = Field(
        default="/data/tokens.json",
        description="Path to store OAuth tokens",
    )

    # Rate limit settings
    rate_limit_buffer: int = Field(
        default=5,
        description="Stop polling when remaining calls falls below this",
    )

    # Logging
    log_level: str = Field(
        default="INFO",
        description="Logging level",
    )


def get_settings() -> Settings:
    """Get application settings."""
    return Settings()
