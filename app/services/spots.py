from datetime import datetime, timezone
from typing import Iterable

from app.schemas.spot import SpotOut
from app.services.confidence import (
    ConfidenceEvent,
    EventType,
    MATCH_RADIUS_METERS,
    compute_confidence,
    haversine_meters,
)


def parse_bbox(bbox_str: str) -> tuple[float, float, float, float]:
    """Parse 'min_lon,min_lat,max_lon,max_lat' into validated float tuple."""
    parts = [p.strip() for p in bbox_str.split(",")]
    if len(parts) != 4:
        raise ValueError("bbox must have 4 comma-separated numbers: min_lon,min_lat,max_lon,max_lat")
    min_lon, min_lat, max_lon, max_lat = (float(p) for p in parts)
    if not (-180.0 <= min_lon <= 180.0 and -180.0 <= max_lon <= 180.0):
        raise ValueError("longitude must be within [-180, 180]")
    if not (-90.0 <= min_lat <= 90.0 and -90.0 <= max_lat <= 90.0):
        raise ValueError("latitude must be within [-90, 90]")
    if min_lon >= max_lon or min_lat >= max_lat:
        raise ValueError("bbox min values must be less than max values")
    return min_lon, min_lat, max_lon, max_lat


def _as_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _derive_status(bucket: str, deny_count: int, confirm_count: int) -> str:
    if deny_count > confirm_count and bucket == "Low":
        return "disputed"
    if bucket == "Low":
        return "stale"
    return "active"


def group_events_into_spots(events: Iterable, now: datetime) -> list[SpotOut]:
    """Cluster REPORT events by category and 150m radius and compute confidence."""
    now_utc = _as_utc(now)
    event_list = list(events)
    if not event_list:
        return []

    conf_events = [
        ConfidenceEvent(
            id=str(ev.id),
            type=ev.type,
            category=ev.category,
            author_id=str(ev.author_id),
            observed_at=_as_utc(ev.observed_at),
            lat=float(ev.lat),
            lon=float(ev.lon),
            ref_id=str(ev.ref_id) if ev.ref_id else None,
        )
        for ev in event_list
    ]
    by_id = {str(ev.id): ev for ev in event_list}

    reports = sorted(
        (ce for ce in conf_events if ce.type == EventType.REPORT.value),
        key=lambda e: e.observed_at,
        reverse=True,
    )
    non_reports = [ce for ce in conf_events if ce.type != EventType.REPORT.value]

    clusters: list[list[ConfidenceEvent]] = []
    for report in reports:
        placed = False
        for cluster in clusters:
            anchor = cluster[0]
            if (
                anchor.category == report.category
                and haversine_meters(anchor.lat, anchor.lon, report.lat, report.lon)
                <= MATCH_RADIUS_METERS
            ):
                cluster.append(report)
                placed = True
                break
        if not placed:
            clusters.append([report])

    spots: list[SpotOut] = []
    for cluster in clusters:
        anchor = cluster[0]
        raw_anchor = by_id[anchor.id]
        # Extra REPORTs in the same cluster from different authors act like confirmations.
        extra_confirms = [
            ConfidenceEvent(
                id=r.id,
                type=EventType.CONFIRM.value,
                category=r.category,
                author_id=r.author_id,
                observed_at=r.observed_at,
                lat=r.lat,
                lon=r.lon,
                ref_id=anchor.id,
            )
            for r in cluster[1:]
        ]
        result = compute_confidence(anchor, [*extra_confirms, *non_reports], now_utc)
        newest_age_seconds = max(0, int(round(result.newest_age_hours * 3600.0)))
        newest_observed = max(
            [anchor.observed_at, *(r.observed_at for r in cluster[1:])]
        )
        spots.append(
            SpotOut(
                id=raw_anchor.id,
                category=anchor.category,
                lat=anchor.lat,
                lon=anchor.lon,
                status=_derive_status(result.bucket, result.deny_count, result.confirm_count),
                confidence=round(result.confidence, 4),
                bucket=result.bucket,
                support=round(result.support, 4),
                deny=round(result.deny, 4),
                confirm_count=result.confirm_count,
                deny_count=result.deny_count,
                report_count=len(cluster),
                newest_observed_at=newest_observed,
                newest_age_seconds=newest_age_seconds,
                payload=dict(raw_anchor.payload or {}),
            )
        )
    return spots
