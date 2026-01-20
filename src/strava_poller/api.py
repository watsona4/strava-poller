"""Strava API client."""

import logging
from dataclasses import dataclass, field
from typing import Any

import aiohttp

logger = logging.getLogger(__name__)

BASE_URL = "https://www.strava.com/api/v3"


@dataclass
class RateLimitInfo:
    """Rate limit information from API response."""

    used_15m: int = 0
    limit_15m: int = 100
    used_daily: int = 0
    limit_daily: int = 1000

    @property
    def remaining_15m(self) -> int:
        """Remaining calls in 15-minute window."""
        return max(0, self.limit_15m - self.used_15m)

    @property
    def remaining_daily(self) -> int:
        """Remaining calls today."""
        return max(0, self.limit_daily - self.used_daily)


@dataclass
class StravaAPI:
    """Client for Strava API."""

    _session: aiohttp.ClientSession | None = None
    rate_limit: RateLimitInfo = field(default_factory=RateLimitInfo)

    async def __aenter__(self):
        """Async context manager entry."""
        self._session = aiohttp.ClientSession()
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Async context manager exit."""
        if self._session:
            await self._session.close()
            self._session = None

    def _update_rate_limits(self, headers: dict) -> None:
        """Update rate limit info from response headers."""
        # Strava returns: X-RateLimit-Limit: 100,1000
        #                 X-RateLimit-Usage: 5,50
        limit_header = headers.get("X-RateLimit-Limit", headers.get("x-ratelimit-limit", ""))
        usage_header = headers.get("X-RateLimit-Usage", headers.get("x-ratelimit-usage", ""))

        if limit_header:
            parts = str(limit_header).replace(" ", "").split(",")
            if len(parts) >= 1:
                self.rate_limit.limit_15m = int(parts[0])
            if len(parts) >= 2:
                self.rate_limit.limit_daily = int(parts[1])

        if usage_header:
            parts = str(usage_header).replace(" ", "").split(",")
            if len(parts) >= 1:
                self.rate_limit.used_15m = int(parts[0])
            if len(parts) >= 2:
                self.rate_limit.used_daily = int(parts[1])

        logger.debug(
            "Rate limits: %d/%d (15m), %d/%d (daily)",
            self.rate_limit.used_15m,
            self.rate_limit.limit_15m,
            self.rate_limit.used_daily,
            self.rate_limit.limit_daily,
        )

    async def _get(self, endpoint: str, token: str, params: dict | None = None) -> dict | list | None:
        """Make authenticated GET request."""
        if not self._session:
            logger.error("API session not initialized")
            return None

        url = f"{BASE_URL}{endpoint}"
        headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "User-Agent": "StravaPoller/1.0",
        }

        try:
            async with self._session.get(
                url,
                headers=headers,
                params=params,
                timeout=aiohttp.ClientTimeout(total=30),
            ) as resp:
                self._update_rate_limits(dict(resp.headers))

                if resp.status == 200:
                    return await resp.json()
                elif resp.status == 429:
                    logger.warning("Rate limited by Strava API")
                    return None
                else:
                    text = await resp.text()
                    logger.warning("API request failed: %d - %s", resp.status, text[:200])
                    return None
        except Exception as e:
            logger.error("API request error: %s", e)
            return None

    async def get_activities(
        self,
        token: str,
        per_page: int = 50,
        page: int = 1,
    ) -> list[dict[str, Any]] | None:
        """Get list of athlete activities.

        Args:
            token: OAuth access token
            per_page: Number of activities per page (max 200)
            page: Page number

        Returns:
            List of activity summaries or None on error
        """
        logger.debug("Fetching activities (page=%d, per_page=%d)", page, per_page)
        result = await self._get(
            "/athlete/activities",
            token,
            params={"per_page": per_page, "page": page},
        )
        if isinstance(result, list):
            logger.info("Fetched %d activities", len(result))
            return result
        return None

    async def get_activity(self, token: str, activity_id: int) -> dict[str, Any] | None:
        """Get detailed activity information.

        Args:
            token: OAuth access token
            activity_id: Activity ID

        Returns:
            Activity details or None on error
        """
        logger.debug("Fetching activity details: %d", activity_id)
        result = await self._get(
            f"/activities/{activity_id}",
            token,
            params={"include_all_efforts": "false"},
        )
        if isinstance(result, dict):
            return result
        return None

    async def get_activity_photos(
        self,
        token: str,
        activity_id: int,
        size: int = 2048,
    ) -> list[dict[str, Any]] | None:
        """Get photos for an activity.

        Args:
            token: OAuth access token
            activity_id: Activity ID
            size: Photo size (max 2048)

        Returns:
            List of photo data or None on error
        """
        logger.debug("Fetching photos for activity: %d", activity_id)
        result = await self._get(
            f"/activities/{activity_id}/photos",
            token,
            params={"photo_sources": "true", "size": size},
        )
        if isinstance(result, list):
            logger.debug("Fetched %d photos", len(result))
            return result
        return None
