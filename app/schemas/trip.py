from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class EmergencyContact(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=254)


class TripCreateRequest(BaseModel):
    mode: Literal["solo", "group"] = "solo"
    route_name: str = Field(..., min_length=1, max_length=200)
    expected_return: datetime
    grace_minutes: int = Field(default=60, ge=0, le=1440)
    contacts: list[EmergencyContact] = Field(..., min_length=1)
    allow_rescue_card: bool = True


class TripPositionIn(BaseModel):
    recorded_at: datetime
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    alt: float | None = None
    accuracy_m: float | None = Field(default=None, ge=0.0)


class TripPositionsBatchRequest(BaseModel):
    positions: list[TripPositionIn] = Field(..., min_length=1, max_length=500)


class TripOut(BaseModel):
    id: UUID
    owner_id: UUID
    mode: str
    route_name: str
    start_at: datetime | None = None
    expected_return: datetime
    grace_minutes: int
    status: str
    share_token: str
    family_link: str
    contacts: list[EmergencyContact]
    last_lat: float | None = None
    last_lon: float | None = None
    last_seen: datetime | None = None
    allow_rescue_card: bool


class PublicTripPosition(BaseModel):
    lat: float | None = None
    lon: float | None = None
    seen_at: datetime | None = None


class PublicRescueCard(BaseModel):
    owner_phone: str
    route_name: str
    contacts_count: int
    grace_minutes: int


class PublicTripOut(BaseModel):
    route_name: str
    mode: str
    status: str
    start_at: datetime | None = None
    expected_return: datetime
    grace_minutes: int
    last_position: PublicTripPosition
    rescue_card: PublicRescueCard | None = None
