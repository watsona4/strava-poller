"""OAuth2 token management for Strava API."""

import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path

import aiohttp

logger = logging.getLogger(__name__)

TOKEN_URL = "https://www.strava.com/oauth/token"


@dataclass
class TokenData:
    """OAuth2 token data."""

    access_token: str = ""
    refresh_token: str = ""
    access_expiry: float = 0.0

    def is_access_valid(self, margin: int = 300) -> bool:
        """Check if access token is still valid."""
        return self.access_token and time.time() < (self.access_expiry - margin)


@dataclass
class AuthManager:
    """Manages Strava OAuth2 authentication."""

    client_id: str
    client_secret: str
    initial_refresh_token: str
    token_file: str
    refresh_margin: int = 300
    _tokens: TokenData = field(default_factory=TokenData)
    _session: aiohttp.ClientSession | None = None

    async def __aenter__(self):
        """Async context manager entry."""
        self._session = aiohttp.ClientSession()
        self._load_tokens()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self._session:
            await self._session.close()
            self._session = None

    def _load_tokens(self) -> None:
        """Load tokens from file if exists, otherwise use initial refresh token."""
        path = Path(self.token_file)
        if path.exists():
            try:
                data = json.loads(path.read_text())
                self._tokens = TokenData(
                    access_token=data.get("access_token", ""),
                    refresh_token=data.get("refresh_token", ""),
                    access_expiry=data.get("access_expiry", 0.0),
                )
                logger.info("Loaded tokens from %s", self.token_file)
            except Exception as e:
                logger.warning("Failed to load tokens: %s", e)
                self._tokens.refresh_token = self.initial_refresh_token
        else:
            # Use initial refresh token from config
            self._tokens.refresh_token = self.initial_refresh_token
            logger.info("Using initial refresh token from config")

    def _save_tokens(self) -> None:
        """Save tokens to file."""
        path = Path(self.token_file)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(
                {
                    "access_token": self._tokens.access_token,
                    "refresh_token": self._tokens.refresh_token,
                    "access_expiry": self._tokens.access_expiry,
                }
            )
        )
        logger.debug("Saved tokens to %s", self.token_file)

    def _parse_token_response(self, data: dict) -> None:
        """Parse and store token response."""
        now = time.time()
        expires_in = data.get("expires_in", 0)

        self._tokens = TokenData(
            access_token=data.get("access_token", ""),
            refresh_token=data.get("refresh_token", self._tokens.refresh_token),
            access_expiry=now + expires_in - 5,
        )
        self._save_tokens()

    async def _refresh_grant(self) -> bool:
        """Refresh access token using refresh token."""
        if not self._session or not self._tokens.refresh_token:
            logger.error("No refresh token available")
            return False

        logger.info("Refreshing access token")
        try:
            async with self._session.post(
                TOKEN_URL,
                data={
                    "client_id": self.client_id,
                    "client_secret": self.client_secret,
                    "grant_type": "refresh_token",
                    "refresh_token": self._tokens.refresh_token,
                },
                headers={"Content-Type": "application/x-www-form-urlencoded"},
            ) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    self._parse_token_response(data)
                    logger.info("Token refresh successful")
                    return True
                else:
                    text = await resp.text()
                    logger.error("Token refresh failed: %d - %s", resp.status, text)
                    return False
        except Exception as e:
            logger.error("Token refresh error: %s", e)
            return False

    async def ensure_valid_token(self) -> str | None:
        """Ensure we have a valid access token, refreshing as needed.

        Returns the access token if successful, None otherwise.
        """
        # Check if current access token is valid
        if self._tokens.is_access_valid(self.refresh_margin):
            return self._tokens.access_token

        # Try refresh
        if await self._refresh_grant():
            return self._tokens.access_token

        return None

    @property
    def access_token(self) -> str:
        """Get current access token."""
        return self._tokens.access_token

    @property
    def refresh_token(self) -> str:
        """Get current refresh token."""
        return self._tokens.refresh_token
