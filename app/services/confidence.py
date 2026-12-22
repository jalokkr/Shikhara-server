from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
import math
from typing import Iterable


class EventType(str, Enum):
    REPORT = "REPORT"
    CONFIRM = "CONFIRM"
    DENY = "DENY"


class Category(str, Enum):
    RIVER_LEVEL = "RIVER_LEVEL"
    LANDSLIDE_BLOCKED = "LANDSLIDE_BLOCKED"
    SNOW_ICE = "SNOW_ICE"
    BRIDGE = "BRIDGE"
    WATER_SOURCE = "WATER_SOURCE"
    SHELTER_CAMP = "SHELTER_CAMP"


HALF_LIVES_HOURS: dict[str, float] = {
    Category.RIVER_LEVEL.value: 4.0,
    Category.SHELTER_CAMP.value: 6.0,
    Category.SNOW_ICE.value: 18.0,
    Category.WATER_SOURCE.value: 72.0,
    Category.LANDSLIDE_BLOCKED.value: 168.0,
    Category.BRIDGE.value: 720.0,
}

MATCH_RADIUS_METERS = 150.0
EARTH_RADIUS_METERS = 6_371_000.0
DENY_PENALTY_WEIGHT = 0.6


@dataclass(frozen=True)
class ConfidenceEvent:
    id: str
    type: str  # REPORT | CONFIRM | DENY
    category: str
    author_id: str
    observed_at: datetime
    lat: float
    lon: float
    ref_id: str | None = None


@dataclass(frozen=True)
class ConfidenceResult:
    support: float
    deny: float
    confidence: float
    bucket: str  # Low | Medium | High
    confirm_count: int
    deny_count: int
    newest_age_hours: float


def _ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def haversine_meters(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)
    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_METERS * c


def decay_weight(age_hours: float, half_life_hours: float) -> float:
    if half_life_hours <= 0:
        raise ValueError("half_life_hours must be positive")
    clamped_age = max(0.0, age_hours)
    return 0.5 ** (clamped_age / half_life_hours)


def confidence_bucket(confidence: float) -> str:
    if confidence < 0.35:
        return "Low"
    if confidence < 0.7:
        return "Medium"
    return "High"


def events_match_report(report: ConfidenceEvent, candidate: ConfidenceEvent) -> bool:
    """True if candidate is a CONFIRM/DENY matching category, author, and 150m rules."""
    if candidate.type not in (EventType.CONFIRM.value, EventType.DENY.value):
        return False
    if candidate.category != report.category:
        return False
    if candidate.author_id == report.author_id:
        return False
    return haversine_meters(report.lat, report.lon, candidate.lat, candidate.lon) <= MATCH_RADIUS_METERS


def compute_confidence(
    report: ConfidenceEvent,
    candidates: Iterable[ConfidenceEvent],
    now: datetime,
) -> ConfidenceResult:
    if report.category not in HALF_LIVES_HOURS:
        raise ValueError(f"Unknown category: {report.category}")
    half_life = HALF_LIVES_HOURS[report.category]
    now_utc = _ensure_utc(now)

    report_age_h = max(0.0, (now_utc - _ensure_utc(report.observed_at)).total_seconds() / 3600.0)
    support_product = 1.0 - decay_weight(report_age_h, half_life)
    deny_product = 1.0
    confirm_count = 0
    deny_count = 0
    newest_age_h = report_age_h

    for ev in candidates:
        if ev.id == report.id:
            continue
        if not events_match_report(report, ev):
            continue
        age_h = max(0.0, (now_utc - _ensure_utc(ev.observed_at)).total_seconds() / 3600.0)
        w = decay_weight(age_h, half_life)
        if ev.type == EventType.CONFIRM.value:
            support_product *= 1.0 - w
            confirm_count += 1
            newest_age_h = min(newest_age_h, age_h)
        elif ev.type == EventType.DENY.value:
            deny_product *= 1.0 - w
            deny_count += 1
            newest_age_h = min(newest_age_h, age_h)

    support = 1.0 - support_product
    deny = 1.0 - deny_product
    confidence = max(0.0, support - DENY_PENALTY_WEIGHT * deny)

    return ConfidenceResult(
        support=support,
        deny=deny,
        confidence=confidence,
        bucket=confidence_bucket(confidence),
        confirm_count=confirm_count,
        deny_count=deny_count,
        newest_age_hours=newest_age_h,
    )
