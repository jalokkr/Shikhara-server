from datetime import datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.models.trip import Trip
from app.models.user import User
from app.schemas.trip import PublicRescueCard, PublicTripOut, PublicTripPosition, TripOut
from app.services.notifier import ContactInfo, Notifier, TripAlert


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def build_family_link(share_token: str, settings: Settings) -> str:
    return f"{settings.family_link_base_url.rstrip('/')}/{share_token}"


def trip_to_out(trip: Trip, settings: Settings) -> TripOut:
    return TripOut(
        id=trip.id,
        owner_id=trip.owner_id,
        mode=trip.mode,
        route_name=trip.route_name,
        start_at=trip.start_at,
        expected_return=trip.expected_return,
        grace_minutes=trip.grace_minutes,
        status=trip.status,
        share_token=trip.share_token,
        family_link=build_family_link(trip.share_token, settings),
        contacts=trip.contacts,
        last_lat=trip.last_lat,
        last_lon=trip.last_lon,
        last_seen=trip.last_seen,
        allow_rescue_card=trip.allow_rescue_card,
    )


def trip_to_public_out(trip: Trip, owner_phone: str) -> PublicTripOut:
    rescue_card = (
        PublicRescueCard(
            owner_phone=owner_phone,
            route_name=trip.route_name,
            contacts_count=len(trip.contacts or []),
            grace_minutes=trip.grace_minutes,
        )
        if trip.allow_rescue_card
        else None
    )
    return PublicTripOut(
        route_name=trip.route_name,
        mode=trip.mode,
        status=trip.status,
        start_at=trip.start_at,
        expected_return=trip.expected_return,
        grace_minutes=trip.grace_minutes,
        last_position=PublicTripPosition(
            lat=trip.last_lat,
            lon=trip.last_lon,
            seen_at=trip.last_seen,
        ),
        rescue_card=rescue_card,
    )


def build_alert(kind: str, trip: Trip, owner_phone: str, settings: Settings) -> TripAlert:
    contacts = [
        ContactInfo(
            name=c.get("name", "Contact"),
            phone=c.get("phone"),
            email=c.get("email"),
        )
        for c in (trip.contacts or [])
    ]
    return TripAlert(
        kind=kind,
        trip_id=str(trip.id),
        route_name=trip.route_name,
        owner_phone=owner_phone,
        start_at=_as_utc(trip.start_at),
        expected_return=_as_utc(trip.expected_return) or datetime.now(timezone.utc),
        grace_minutes=trip.grace_minutes,
        last_lat=trip.last_lat,
        last_lon=trip.last_lon,
        last_seen=_as_utc(trip.last_seen),
        family_link=build_family_link(trip.share_token, settings),
        contacts=contacts,
    )


def is_trip_overdue(trip: Trip, now: datetime) -> bool:
    if trip.status != "active":
        return False
    expected = _as_utc(trip.expected_return)
    if expected is None:
        return False
    now_utc = _as_utc(now) or datetime.now(timezone.utc)
    return now_utc > expected + timedelta(minutes=trip.grace_minutes)


def mark_overdue_trips(
    db: Session,
    notifier: Notifier,
    settings: Settings,
    now: datetime | None = None,
) -> list[Trip]:
    """Find active trips past expected_return + grace_minutes, mark overdue, notify."""
    current = _as_utc(now) or datetime.now(timezone.utc)
    rows = db.execute(
        select(Trip, User.phone)
        .join(User, User.id == Trip.owner_id)
        .where(Trip.status == "active")
    ).all()

    marked: list[Trip] = []
    for trip, owner_phone in rows:
        if not is_trip_overdue(trip, current):
            continue
        trip.status = "overdue"
        trip.updated_at = current
        marked.append(trip)
        db.add(trip)

    if marked:
        db.commit()
        for trip, owner_phone in rows:
            if trip in marked:
                notifier.notify(build_alert("overdue", trip, owner_phone, settings))
    return marked
