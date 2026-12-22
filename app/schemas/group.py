from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, Field


class GroupCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    trip_id: UUID | None = None


class GroupJoinRequest(BaseModel):
    join_token: str | None = Field(default=None, max_length=96)
    join_code: str | None = Field(default=None, max_length=12)


class GroupLocationUpdate(BaseModel):
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    recorded_at: datetime | None = None


class GroupMemberOut(BaseModel):
    user_id: UUID
    phone: str
    display_name: str | None = None
    role: str
    joined_at: datetime
    last_lat: float | None = None
    last_lon: float | None = None
    last_seen: datetime | None = None


class GroupSummaryOut(BaseModel):
    id: UUID
    name: str
    owner_id: UUID
    trip_id: UUID | None = None
    join_code: str
    qr_payload: str
    role: str
    member_count: int
    created_at: datetime


class GroupDetailOut(BaseModel):
    id: UUID
    name: str
    owner_id: UUID
    trip_id: UUID | None = None
    join_code: str
    join_token: str
    qr_payload: str
    is_active: bool
    created_at: datetime
    members: list[GroupMemberOut]
