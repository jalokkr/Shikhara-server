import logging
from abc import ABC, abstractmethod
from dataclasses import dataclass
from datetime import datetime

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ContactInfo:
    name: str
    phone: str | None = None
    email: str | None = None


@dataclass(frozen=True)
class TripAlert:
    kind: str  # "overdue" | "safe"
    trip_id: str
    route_name: str
    owner_phone: str
    start_at: datetime | None
    expected_return: datetime
    grace_minutes: int
    last_lat: float | None
    last_lon: float | None
    last_seen: datetime | None
    family_link: str
    contacts: list[ContactInfo]


def format_alert_message(alert: TripAlert) -> str:
    pos = (
        f"{alert.last_lat:.5f}, {alert.last_lon:.5f} at {alert.last_seen.isoformat()}"
        if alert.last_lat is not None and alert.last_lon is not None and alert.last_seen is not None
        else "unknown (no GPS fix uploaded)"
    )
    start_str = alert.start_at.isoformat() if alert.start_at else "not recorded"
    if alert.kind == "safe":
        return (
            f"[SHIKHARA SAFE] Trekker {alert.owner_phone} checked in / ended trip.\n"
            f"Route: {alert.route_name}\n"
            f"Last position: {pos}\n"
            f"Family link: {alert.family_link}"
        )
    return (
        f"[SHIKHARA OVERDUE ALERT] Trip is overdue.\n"
        f"Trekker: {alert.owner_phone}\n"
        f"Route: {alert.route_name}\n"
        f"Plan: started {start_str}, expected return {alert.expected_return.isoformat()} "
        f"(+{alert.grace_minutes} min grace)\n"
        f"Last position: {pos}\n"
        f"Family link: {alert.family_link}"
    )


class Notifier(ABC):
    @abstractmethod
    def notify(self, alert: TripAlert) -> None:
        """Deliver a trip alert to all configured emergency contacts."""


class ConsoleNotifier(Notifier):
    """Logs and prints trip alerts for local development and demos."""

    def __init__(self) -> None:
        self.sent: list[TripAlert] = []

    def notify(self, alert: TripAlert) -> None:
        self.sent.append(alert)
        recipients = ", ".join(
            f"{c.name} ({c.phone or c.email or 'no-contact'})" for c in alert.contacts
        )
        message = format_alert_message(alert)
        logger.warning("Alert to [%s]: %s", recipients, message)
        print(f"=== NOTIFY [{recipients}] ===\n{message}\n===", flush=True)


class SmsGatewayNotifier(Notifier):
    """Stub for a future SMS gateway (e.g., Twilio, MSG91, AWS SNS)."""

    def notify(self, alert: TripAlert) -> None:
        # TODO: Send SMS via configured gateway to each contact phone number.
        raise NotImplementedError("SMS gateway notifier is not implemented in Milestone 1")
