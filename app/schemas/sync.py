from datetime import datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, Field

from app.services.confidence import Category, EventType

EventTypeLiteral = Literal[
    EventType.REPORT.value,
    EventType.CONFIRM.value,
    EventType.DENY.value,
]

CategoryLiteral = Literal[
    Category.RIVER_LEVEL.value,
    Category.LANDSLIDE_BLOCKED.value,
    Category.SNOW_ICE.value,
    Category.BRIDGE.value,
    Category.WATER_SOURCE.value,
    Category.SHELTER_CAMP.value,
]


class EventIn(BaseModel):
    id: UUID
    type: EventTypeLiteral
    category: CategoryLiteral
    device_id: str = Field(..., min_length=1, max_length=128)
    observed_at: datetime
    lat: float = Field(..., ge=-90.0, le=90.0)
    lon: float = Field(..., ge=-180.0, le=180.0)
    alt: float | None = None
    ref_id: UUID | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class SyncPushRequest(BaseModel):
    events: list[EventIn]


class SyncPushResponse(BaseModel):
    accepted: list[UUID]
    rejected: list[dict[str, str]] = Field(default_factory=list)
    server_time: datetime


class EventOut(BaseModel):
    seq: int
    id: UUID
    type: str
    category: str
    author_id: UUID
    device_id: str
    observed_at: datetime
    received_at: datetime
    lat: float
    lon: float
    alt: float | None = None
    ref_id: UUID | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class SyncPullResponse(BaseModel):
    events: list[EventOut]
    next_cursor: int
    has_more: bool
    server_time: datetime
