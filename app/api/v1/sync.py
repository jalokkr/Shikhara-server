from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.security import get_current_user
from app.db.session import get_db
from app.models.event import Event
from app.models.user import User
from app.schemas.sync import EventOut, SyncPullResponse, SyncPushRequest, SyncPushResponse
from app.services.regions import get_region

router = APIRouter(prefix="/sync", tags=["sync"])


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _event_to_out(ev: Event) -> EventOut:
    return EventOut(
        seq=ev.seq,
        id=ev.id,
        type=ev.type,
        category=ev.category,
        author_id=ev.author_id,
        device_id=ev.device_id,
        observed_at=_as_utc(ev.observed_at),
        received_at=_as_utc(ev.received_at),
        lat=ev.lat,
        lon=ev.lon,
        alt=ev.alt,
        ref_id=ev.ref_id,
        payload=dict(ev.payload or {}),
    )


@router.post("/push", response_model=SyncPushResponse)
def sync_push(
    body: SyncPushRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> SyncPushResponse:
    limiter = request.app.state.push_rate_limiter
    if not limiter.allow(str(current_user.id)):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Push rate limit exceeded; retry shortly",
        )

    if len(body.events) > settings.sync_max_batch_size:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=f"Batch size exceeds maximum of {settings.sync_max_batch_size}",
        )

    server_time = datetime.now(timezone.utc)
    max_allowed_future = server_time + timedelta(seconds=settings.sync_future_skew_seconds)

    accepted: list[UUID] = []
    rejected: list[dict[str, str]] = []
    is_postgres = db.bind is not None and db.bind.dialect.name == "postgresql"

    for ev in body.events:
        observed_utc = _as_utc(ev.observed_at)
        if observed_utc > max_allowed_future:
            rejected.append({"id": str(ev.id), "reason": "observed_at_in_future"})
            continue

        row = {
            "id": ev.id,
            "type": ev.type,
            "category": ev.category,
            "author_id": current_user.id,
            "device_id": ev.device_id,
            "observed_at": observed_utc,
            "received_at": server_time,
            "lat": ev.lat,
            "lon": ev.lon,
            "alt": ev.alt,
            "geom": f"SRID=4326;POINT({ev.lon} {ev.lat})",
            "ref_id": ev.ref_id,
            "payload": ev.payload,
        }

        if is_postgres:
            stmt = pg_insert(Event).values(**row).on_conflict_do_nothing(index_elements=[Event.id])
            db.execute(stmt)
        else:
            existing = db.execute(select(Event.id).where(Event.id == ev.id)).scalar_one_or_none()
            if existing is None:
                db.add(Event(**row))
        accepted.append(ev.id)

    db.commit()
    return SyncPushResponse(accepted=accepted, rejected=rejected, server_time=server_time)


@router.get("/pull", response_model=SyncPullResponse)
def sync_pull(
    region: str | None = Query(default=None),
    cursor: int = Query(default=0, ge=0),
    limit: int = Query(default=200, ge=1, le=500),
    _current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SyncPullResponse:
    stmt = select(Event).where(Event.seq > cursor)
    if region:
        reg = get_region(region)
        if reg is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Region '{region}' not found",
            )
        min_lon, min_lat, max_lon, max_lat = reg.bbox
        stmt = stmt.where(
            Event.lon >= min_lon,
            Event.lon <= max_lon,
            Event.lat >= min_lat,
            Event.lat <= max_lat,
        )

    rows = db.execute(stmt.order_by(Event.seq.asc()).limit(limit + 1)).scalars().all()
    has_more = len(rows) > limit
    page = rows[:limit]
    next_cursor = page[-1].seq if page else cursor

    return SyncPullResponse(
        events=[_event_to_out(ev) for ev in page],
        next_cursor=next_cursor,
        has_more=has_more,
        server_time=datetime.now(timezone.utc),
    )
