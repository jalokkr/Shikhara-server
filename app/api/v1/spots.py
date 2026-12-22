from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.event import Event
from app.schemas.spot import SpotsResponse
from app.services.spots import group_events_into_spots, parse_bbox

router = APIRouter(prefix="/spots", tags=["spots"])


@router.get("", response_model=SpotsResponse)
def list_spots(
    bbox: str = Query(..., description="min_lon,min_lat,max_lon,max_lat"),
    db: Session = Depends(get_db),
) -> SpotsResponse:
    try:
        min_lon, min_lat, max_lon, max_lat = parse_bbox(bbox)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    rows = (
        db.execute(
            select(Event).where(
                Event.lon >= min_lon,
                Event.lon <= max_lon,
                Event.lat >= min_lat,
                Event.lat <= max_lat,
            )
        )
        .scalars()
        .all()
    )
    now = datetime.now(timezone.utc)
    spots = group_events_into_spots(rows, now)
    return SpotsResponse(spots=spots, server_time=now)
