from datetime import datetime, timedelta, timezone

from app.services.trips import mark_overdue_trips
from tests.conftest import auth_headers


def test_trip_lifecycle_overdue_alert_and_safe_notification(
    client,
    db_session,
    notifier,
    test_settings,
) -> None:
    h = auth_headers(client, "+919111111111")
    now = datetime.now(timezone.utc)

    created = client.post(
        "/v1/trips",
        json={
            "mode": "solo",
            "route_name": "Triund Ridge",
            "expected_return": (now - timedelta(minutes=5)).isoformat(),
            "grace_minutes": 1,
            "contacts": [{"name": "Asha", "phone": "+919222222222"}],
            "allow_rescue_card": True,
        },
        headers=h,
    )
    assert created.status_code == 201
    trip = created.json()
    trip_id = trip["id"]
    token = trip["share_token"]
    assert trip["status"] == "planned"

    started = client.post(f"/v1/trips/{trip_id}/start", headers=h)
    assert started.status_code == 200
    assert started.json()["status"] == "active"

    pos = client.post(
        f"/v1/trips/{trip_id}/positions",
        json={
            "positions": [
                {
                    "recorded_at": (now - timedelta(minutes=10)).isoformat(),
                    "lat": 32.2491,
                    "lon": 76.3368,
                    "alt": 2450.0,
                    "accuracy_m": 8.0,
                }
            ]
        },
        headers=h,
    )
    assert pos.status_code == 200
    assert pos.json()["accepted"] == 1

    # Public share page before overdue.
    pub = client.get(f"/v1/public/trips/{token}")
    assert pub.status_code == 200
    pub_body = pub.json()
    assert pub_body["route_name"] == "Triund Ridge"
    assert pub_body["last_position"]["lat"] == 32.2491
    assert pub_body["rescue_card"]["owner_phone"] == "+919111111111"

    # Trigger overdue sweep.
    marked = mark_overdue_trips(db_session, notifier, test_settings, now=now)
    assert len(marked) == 1
    assert len(notifier.sent) == 1
    assert notifier.sent[0].kind == "overdue"
    assert notifier.sent[0].last_lat == 32.2491
    assert token in notifier.sent[0].family_link

    pub_overdue = client.get(f"/v1/public/trips/{token}").json()
    assert pub_overdue["status"] == "overdue"

    # Trekker checks in late -> status becomes safe and contacts notified.
    chk = client.post(f"/v1/trips/{trip_id}/checkin", headers=h)
    assert chk.status_code == 200
    assert chk.json()["status"] == "safe"
    assert len(notifier.sent) == 2
    assert notifier.sent[1].kind == "safe"


def test_trip_end_normally_and_missing_public_token(client) -> None:
    h = auth_headers(client, "+919333333333")
    now = datetime.now(timezone.utc)
    created = client.post(
        "/v1/trips",
        json={
            "mode": "solo",
            "route_name": "Kareri Lake",
            "expected_return": (now + timedelta(hours=4)).isoformat(),
            "grace_minutes": 30,
            "contacts": [{"name": "Ravi", "email": "ravi@example.com"}],
            "allow_rescue_card": False,
        },
        headers=h,
    )
    trip_id = created.json()["id"]
    token = created.json()["share_token"]
    assert client.post(f"/v1/trips/{trip_id}/start", headers=h).status_code == 200
    ended = client.post(f"/v1/trips/{trip_id}/end", headers=h)
    assert ended.status_code == 200
    assert ended.json()["status"] == "ended"

    pub = client.get(f"/v1/public/trips/{token}")
    assert pub.status_code == 200
    assert pub.json()["rescue_card"] is None

    assert client.get("/v1/public/trips/does-not-exist").status_code == 404
