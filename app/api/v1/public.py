from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.session import get_db
from app.models.trip import Trip
from app.models.user import User
from app.schemas.trip import PublicTripOut
from app.services.trips import trip_to_public_out

router = APIRouter(prefix="/public", tags=["public"])


@router.get("/trips/{share_token}", response_model=PublicTripOut)
def get_public_trip(
    share_token: str,
    db: Session = Depends(get_db),
) -> PublicTripOut:
    row = db.execute(
        select(Trip, User.phone)
        .join(User, User.id == Trip.owner_id)
        .where(Trip.share_token == share_token)
    ).first()
    if row is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Shared trip not found",
        )
    trip, owner_phone = row
    return trip_to_public_out(trip, owner_phone)
