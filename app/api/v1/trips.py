from datetime import datetime, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.trip import Trip, TripPosition
from app.models.user import User
from app.schemas.trip import TripCreateRequest, TripOut, TripPositionsBatchRequest
from app.services.trips import build_alert, trip_to_out

router = APIRouter(prefix="/trips", tags=["trips"])


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _get_owned_trip(trip_id: UUID, user: User, db: Session) -> Trip:
    trip = db.get(Trip, trip_id)
    if trip is None or trip.owner_id != user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Trip not found",
        )
    return trip


@router.post("", response_model=TripOut, status_code=status.HTTP_201_CREATED)
def create_trip(
    body: TripCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TripOut:
    trip = Trip(
        owner_id=current_user.id,
        mode=body.mode,
        route_name=body.route_name.strip(),
        expected_return=_as_utc(body.expected_return),
        grace_minutes=body.grace_minutes,
        status="planned",
        contacts=[c.model_dump() for c in body.contacts],
        allow_rescue_card=body.allow_rescue_card,
    )
    db.add(trip)
    db.commit()
    db.refresh(trip)
    return trip_to_out(trip, settings)


@router.post("/{trip_id}/start", response_model=TripOut)
def start_trip(
    trip_id: UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TripOut:
    trip = _get_owned_trip(trip_id, current_user, db)
    if trip.status in ("ended", "safe"):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Cannot start a trip in status '{trip.status}'",
        )
    now = datetime.now(timezone.utc)
    if trip.start_at is None:
        trip.start_at = now
    trip.status = "active"
    trip.updated_at = now
    db.add(trip)
    db.commit()
    db.refresh(trip)
    return trip_to_out(trip, settings)


@router.post("/{trip_id}/positions")
def upload_positions(
    trip_id: UUID,
    body: TripPositionsBatchRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int | str]:
    trip = _get_owned_trip(trip_id, current_user, db)
    now = datetime.now(timezone.utc)
    latest_seen = _as_utc(trip.last_seen) if trip.last_seen else None
    latest_lat = trip.last_lat
    latest_lon = trip.last_lon

    for pos in body.positions:
        rec_utc = _as_utc(pos.recorded_at)
        db.add(
            TripPosition(
                trip_id=trip.id,
                recorded_at=rec_utc,
                lat=pos.lat,
                lon=pos.lon,
                alt=pos.alt,
                accuracy_m=pos.accuracy_m,
                received_at=now,
            )
        )
        if latest_seen is None or rec_utc >= latest_seen:
            latest_seen = rec_utc
            latest_lat = pos.lat
            latest_lon = pos.lon

    trip.last_seen = latest_seen
    trip.last_lat = latest_lat
    trip.last_lon = latest_lon
    trip.updated_at = now
    db.add(trip)
    db.commit()
    return {"accepted": len(body.positions), "server_time": now.isoformat()}


@router.post("/{trip_id}/checkin", response_model=TripOut)
def checkin_trip(
    trip_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TripOut:
    trip = _get_owned_trip(trip_id, current_user, db)
    now = datetime.now(timezone.utc)
    was_overdue = trip.status == "overdue"
    trip.last_seen = now
    trip.updated_at = now
    if was_overdue:
        trip.status = "safe"
    db.add(trip)
    db.commit()
    db.refresh(trip)

    if was_overdue:
        request.app.state.notifier.notify(build_alert("safe", trip, current_user.phone, settings))
    return trip_to_out(trip, settings)


@router.post("/{trip_id}/end", response_model=TripOut)
def end_trip(
    trip_id: UUID,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TripOut:
    trip = _get_owned_trip(trip_id, current_user, db)
    now = datetime.now(timezone.utc)
    was_overdue = trip.status == "overdue"
    trip.status = "safe" if was_overdue else "ended"
    trip.updated_at = now
    db.add(trip)
    db.commit()
    db.refresh(trip)

    if was_overdue:
        request.app.state.notifier.notify(build_alert("safe", trip, current_user.phone, settings))
    return trip_to_out(trip, settings)
