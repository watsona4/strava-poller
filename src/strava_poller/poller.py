"""Main polling orchestration with change detection."""

import asyncio
import hashlib
import json
import logging
from dataclasses import dataclass, field
from typing import Any

from .api import StravaAPI
from .auth import AuthManager
from .config import Settings
from .webhook import WebhookClient

logger = logging.getLogger(__name__)


def _compute_hash(data: Any) -> str:
    """Compute hash of data for change detection."""
    serialized = json.dumps(data, sort_keys=True, default=str)
    return hashlib.sha256(serialized.encode()).hexdigest()[:16]


@dataclass
class PollerState:
    """Tracks poller state for change detection."""

    activities_hash: str = ""
    latest_activity_id: int | None = None
    last_activities: list[dict[str, Any]] = field(default_factory=list)
    rate_limited_until: float = 0.0


class Poller:
    """Main polling orchestrator."""

    def __init__(
        self,
        settings: Settings,
        auth: AuthManager,
        api: StravaAPI,
        webhook: WebhookClient,
    ):
        self.settings = settings
        self.auth = auth
        self.api = api
        self.webhook = webhook
        self.state = PollerState()
        self._running = False
        self._tasks: list[asyncio.Task] = []

    async def start(self) -> None:
        """Start the poller."""
        logger.info("Starting Strava poller")
        self._running = True

        # Ensure we have a valid token
        token = await self.auth.ensure_valid_token()
        if not token:
            logger.error("Failed to authenticate - check credentials")
            return

        # Initial fetch and send (always send on startup)
        await self._poll_activities(force_send=True)

        # Start polling task
        self._tasks = [
            asyncio.create_task(self._activities_loop()),
        ]

        # Wait for all tasks
        try:
            await asyncio.gather(*self._tasks)
        except asyncio.CancelledError:
            logger.info("Poller tasks cancelled")

    async def stop(self) -> None:
        """Stop the poller."""
        logger.info("Stopping Strava poller")
        self._running = False
        for task in self._tasks:
            task.cancel()

    async def _activities_loop(self) -> None:
        """Poll activities data at configured interval."""
        while self._running:
            await asyncio.sleep(self.settings.activities_interval)
            await self._poll_activities()

    def _is_rate_limited(self) -> bool:
        """Check if we should skip due to rate limits."""
        import time

        if time.time() < self.state.rate_limited_until:
            logger.info("Rate limited, skipping poll")
            return True

        if self.api.rate_limit.remaining_15m < self.settings.rate_limit_buffer:
            # Wait until the 15-minute window resets
            self.state.rate_limited_until = time.time() + 16 * 60
            logger.warning(
                "Approaching rate limit (%d remaining), pausing for 16 minutes",
                self.api.rate_limit.remaining_15m,
            )
            return True

        return False

    async def _poll_activities(self, force_send: bool = False) -> None:
        """Poll and process activities data."""
        if self._is_rate_limited():
            return

        token = await self.auth.ensure_valid_token()
        if not token:
            logger.warning("No valid token for activities poll")
            return

        data = await self.api.get_activities(token, per_page=50)
        if data is None:
            return

        # Prepare rate limit info for webhook
        rate_limit_info = {
            "used15": self.api.rate_limit.used_15m,
            "limit15": self.api.rate_limit.limit_15m,
            "remaining15": self.api.rate_limit.remaining_15m,
        }

        # Check for data change
        data_hash = _compute_hash(data)
        if force_send or data_hash != self.state.activities_hash:
            logger.info("Activities data changed, sending webhook")
            self.state.activities_hash = data_hash
            self.state.last_activities = data
            await self.webhook.send_activities(data, rate_limit_info)

            # Check for new latest activity to fetch photos
            if data and self.settings.photos_enabled:
                latest_id = data[0].get("id") if data else None
                if latest_id and latest_id != self.state.latest_activity_id:
                    self.state.latest_activity_id = latest_id
                    await self._fetch_photos(token, latest_id)
        else:
            logger.debug("Activities data unchanged")

    async def _fetch_photos(self, token: str, activity_id: int) -> None:
        """Fetch and send photos for an activity."""
        if self._is_rate_limited():
            return

        photos = await self.api.get_activity_photos(token, activity_id)
        if photos:
            # Find best URL
            chosen_url = None
            for photo in photos:
                urls = photo.get("urls", {})
                chosen_url = (
                    urls.get("2048")
                    or urls.get("1200")
                    or urls.get("1000")
                    or urls.get("600")
                    or photo.get("url")
                )
                if chosen_url:
                    break

            if chosen_url:
                logger.info("Found photo for activity %d", activity_id)
                await self.webhook.send_photos(activity_id, photos, chosen_url)
            else:
                logger.debug("No photos found for activity %d", activity_id)


async def run_poller(settings: Settings) -> None:
    """Run the poller with all components."""
    async with AuthManager(
        client_id=settings.client_id,
        client_secret=settings.client_secret,
        initial_refresh_token=settings.refresh_token,
        token_file=settings.token_file,
        refresh_margin=settings.token_refresh_margin,
    ) as auth:
        async with StravaAPI() as api:
            async with WebhookClient(
                ha_url=settings.ha_url,
                webhook_id=settings.ha_webhook_id,
                token=settings.ha_token,
            ) as webhook:
                poller = Poller(settings, auth, api, webhook)
                await poller.start()
