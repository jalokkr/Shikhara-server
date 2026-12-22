from datetime import datetime
from typing import Any
from uuid import UUID

from pydantic import BaseModel


class SpotOut(BaseModel):
    id: UUID
    category: str
    lat: float
    lon: float
    status: str
    confidence: float
    bucket: str  # Low | Medium | High
    support: float
    deny: float
    confirm_count: int
    deny_count: int
    report_count: int
    newest_observed_at: datetime
    newest_age_seconds: int
    payload: dict[str, Any]


class SpotsResponse(BaseModel):
    spots: list[SpotOut]
    server_time: datetime
