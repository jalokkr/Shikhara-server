import asyncio
import logging

from app.core.config import Settings
from app.db.session import get_session_factory
from app.services.notifier import Notifier
from app.services.trips import mark_overdue_trips

logger = logging.getLogger(__name__)


async def run_overdue_worker(
    settings: Settings,
    notifier: Notifier,
    stop_event: asyncio.Event,
) -> None:
    """Every overdue_check_interval_seconds, mark overdue active trips and notify contacts."""
    interval = max(1, settings.overdue_check_interval_seconds)
    logger.info("Overdue trip worker started (interval=%ss)", interval)
    while not stop_event.is_set():
        try:
            session = get_session_factory()()
            try:
                marked = mark_overdue_trips(session, notifier, settings)
                if marked:
                    logger.info("Marked %d trip(s) overdue", len(marked))
            finally:
                session.close()
        except Exception:
            logger.exception("Error during overdue trip check")

        try:
            await asyncio.wait_for(stop_event.wait(), timeout=interval)
        except asyncio.TimeoutError:
            continue
    logger.info("Overdue trip worker stopped")
