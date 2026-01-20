"""Main entry point for strava-poller."""

import asyncio
import logging
import signal
import sys

from .config import get_settings
from .poller import run_poller


def setup_logging(level: str) -> None:
    """Configure logging."""
    logging.basicConfig(
        level=getattr(logging, level.upper(), logging.INFO),
        format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    # Reduce noise from aiohttp
    logging.getLogger("aiohttp").setLevel(logging.WARNING)


def main() -> None:
    """Main entry point."""
    try:
        settings = get_settings()
    except Exception as e:
        print(f"Configuration error: {e}", file=sys.stderr)
        print("\nRequired environment variables:", file=sys.stderr)
        print("  STRAVA_CLIENT_ID - Strava API client ID", file=sys.stderr)
        print("  STRAVA_CLIENT_SECRET - Strava API client secret", file=sys.stderr)
        print("  STRAVA_REFRESH_TOKEN - Initial refresh token", file=sys.stderr)
        print("  STRAVA_HA_WEBHOOK_ID - Home Assistant webhook ID", file=sys.stderr)
        print("\nOptional environment variables:", file=sys.stderr)
        print("  STRAVA_HA_URL - Home Assistant URL (default: http://homeassistant:8123)", file=sys.stderr)
        print("  STRAVA_HA_TOKEN - Home Assistant access token", file=sys.stderr)
        print("  STRAVA_ACTIVITIES_INTERVAL - Poll interval in seconds (default: 900)", file=sys.stderr)
        print("  STRAVA_PHOTOS_ENABLED - Fetch photos for latest (default: true)", file=sys.stderr)
        print("  STRAVA_LOG_LEVEL - Logging level (default: INFO)", file=sys.stderr)
        sys.exit(1)

    setup_logging(settings.log_level)
    logger = logging.getLogger(__name__)

    logger.info("Starting strava-poller")
    logger.info("  HA URL: %s", settings.ha_url)
    logger.info("  Activities interval: %ds", settings.activities_interval)
    logger.info("  Photos enabled: %s", settings.photos_enabled)

    # Set up signal handlers for graceful shutdown
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    def handle_signal(sig: signal.Signals) -> None:
        logger.info("Received signal %s, shutting down...", sig.name)
        loop.stop()

    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, handle_signal, sig)

    try:
        loop.run_until_complete(run_poller(settings))
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
    finally:
        loop.close()
        logger.info("Shutdown complete")


if __name__ == "__main__":
    main()
