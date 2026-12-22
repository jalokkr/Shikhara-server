from datetime import datetime, timedelta, timezone
from uuid import uuid4

from tests.conftest import auth_headers, make_event_payload


def test_sync_push_idempotent_and_pull_cursor(client) -> None:
    h1 = auth_headers(client, "+919000000001")
    h2 = auth_headers(client, "+919000000002")

    ev_id = str(uuid4())
    ev = make_event_payload(
        id=ev_id,
        observed_at=(datetime.now(timezone.utc) - timedelta(minutes=30)).isoformat(),
    )

    p1 = client.post("/v1/sync/push", json={"events": [ev]}, headers=h1)
    assert p1.status_code == 200
    assert p1.json()["accepted"] == [ev_id]

    # Re-push same event id -> idempotent success, no duplicate row.
    p2 = client.post("/v1/sync/push", json={"events": [ev]}, headers=h1)
    assert p2.status_code == 200
    assert p2.json()["accepted"] == [ev_id]

    pull1 = client.get("/v1/sync/pull?region=sample-valley&cursor=0", headers=h2)
    assert pull1.status_code == 200
    data1 = pull1.json()
    assert len(data1["events"]) == 1
    assert data1["events"][0]["id"] == ev_id
    cursor = data1["next_cursor"]
    assert cursor > 0

    pull2 = client.get(f"/v1/sync/pull?region=sample-valley&cursor={cursor}", headers=h2)
    assert pull2.status_code == 200
    assert pull2.json()["events"] == []
    assert pull2.json()["next_cursor"] == cursor


def test_sync_rejects_future_event_and_oversized_batch(client) -> None:
    h = auth_headers(client, "+919000000003")
    now = datetime.now(timezone.utc)
    future_ev = make_event_payload(observed_at=(now + timedelta(minutes=25)).isoformat())
    ok_ev = make_event_payload(observed_at=(now - timedelta(minutes=5)).isoformat())

    res = client.post("/v1/sync/push", json={"events": [future_ev, ok_ev]}, headers=h)
    assert res.status_code == 200
    body = res.json()
    assert body["accepted"] == [ok_ev["id"]]
    assert len(body["rejected"]) == 1
    assert body["rejected"][0]["id"] == future_ev["id"]

    too_many = [make_event_payload(observed_at=now.isoformat()) for _ in range(201)]
    res_big = client.post("/v1/sync/push", json={"events": too_many}, headers=h)
    assert res_big.status_code == 422


def test_sync_push_rate_limit(client) -> None:
    h = auth_headers(client, "+919000000004")
    client.app.state.push_rate_limiter.max_requests = 2
    client.app.state.push_rate_limiter.reset()
    now = datetime.now(timezone.utc).isoformat()

    assert client.post("/v1/sync/push", json={"events": [make_event_payload(observed_at=now)]}, headers=h).status_code == 200
    assert client.post("/v1/sync/push", json={"events": [make_event_payload(observed_at=now)]}, headers=h).status_code == 200
    assert client.post("/v1/sync/push", json={"events": [make_event_payload(observed_at=now)]}, headers=h).status_code == 429


def test_spots_groups_reports_and_confirms(client) -> None:
    h1 = auth_headers(client, "+919000000011")
    h2 = auth_headers(client, "+919000000012")
    now = datetime.now(timezone.utc)

    report = make_event_payload(
        category="RIVER_LEVEL",
        observed_at=(now - timedelta(hours=4)).isoformat(),
        lat=32.2432,
        lon=76.3213,
    )
    confirm = make_event_payload(
        type="CONFIRM",
        category="RIVER_LEVEL",
        observed_at=(now - timedelta(minutes=1)).isoformat(),
        lat=32.2433,
        lon=76.3214,
        ref_id=report["id"],
        payload={},
    )

    assert client.post("/v1/sync/push", json={"events": [report]}, headers=h1).status_code == 200
    assert client.post("/v1/sync/push", json={"events": [confirm]}, headers=h2).status_code == 200

    res = client.get("/v1/spots?bbox=76.28,32.22,76.38,32.28")
    assert res.status_code == 200
    spots = res.json()["spots"]
    assert len(spots) == 1
    spot = spots[0]
    assert spot["category"] == "RIVER_LEVEL"
    assert spot["confirm_count"] == 1
    assert spot["bucket"] == "High"
    assert spot["confidence"] > 0.9


def test_spots_invalid_bbox(client) -> None:
    res = client.get("/v1/spots?bbox=bad")
    assert res.status_code == 422
