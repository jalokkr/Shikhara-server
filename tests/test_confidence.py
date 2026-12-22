from datetime import datetime

import pytest

from app.services.confidence import (
    ConfidenceEvent,
    compute_confidence,
    confidence_bucket,
    decay_weight,
    haversine_meters,
)
from tests.conftest import load_confidence_vectors

VECTOR_DATA = load_confidence_vectors()
TOL = VECTOR_DATA["tolerance"]


def _parse_event(raw: dict) -> ConfidenceEvent:
    return ConfidenceEvent(
        id=raw["id"],
        type=raw["type"],
        category=raw["category"],
        author_id=raw["author_id"],
        observed_at=datetime.fromisoformat(raw["observed_at"].replace("Z", "+00:00")),
        lat=raw["lat"],
        lon=raw["lon"],
        ref_id=raw.get("ref_id"),
    )


@pytest.mark.parametrize("vec", VECTOR_DATA["vectors"], ids=lambda v: v["name"])
def test_shared_confidence_vectors(vec: dict) -> None:
    now = datetime.fromisoformat(vec["now"].replace("Z", "+00:00"))
    report = _parse_event(vec["report"])
    candidates = [_parse_event(c) for c in vec["candidates"]]
    result = compute_confidence(report, candidates, now)
    exp = vec["expected"]

    assert result.support == pytest.approx(exp["support"], abs=TOL)
    assert result.deny == pytest.approx(exp["deny"], abs=TOL)
    assert result.confidence == pytest.approx(exp["confidence"], abs=TOL)
    assert result.bucket == exp["bucket"]
    assert result.confirm_count == exp["confirm_count"]
    assert result.deny_count == exp["deny_count"]
    assert result.newest_age_hours == pytest.approx(exp["newest_age_hours"], abs=TOL)


def test_bucket_boundaries() -> None:
    assert confidence_bucket(0.0) == "Low"
    assert confidence_bucket(0.3499) == "Low"
    assert confidence_bucket(0.35) == "Medium"
    assert confidence_bucket(0.6999) == "Medium"
    assert confidence_bucket(0.7) == "High"
    assert confidence_bucket(1.0) == "High"


def test_decay_weight_rejects_non_positive_half_life() -> None:
    with pytest.raises(ValueError):
        decay_weight(1.0, 0.0)


def test_haversine_sanity() -> None:
    assert haversine_meters(32.2432, 76.3213, 32.2432, 76.3213) == pytest.approx(0.0, abs=0.01)
    assert 140.0 < haversine_meters(32.2432, 76.3213, 32.2445, 76.3213) < 150.0
