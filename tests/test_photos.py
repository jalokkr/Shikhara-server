from datetime import datetime, timezone
from uuid import uuid4

from tests.conftest import auth_headers, make_event_payload


def test_upload_event_photo_and_validation(client) -> None:
    h1 = auth_headers(client, "+919444444401")
    h2 = auth_headers(client, "+919444444402")
    ev = make_event_payload(observed_at=datetime.now(timezone.utc).isoformat())
    assert client.post("/v1/sync/push", json={"events": [ev]}, headers=h1).status_code == 200
    ev_id = ev["id"]

    # Non-author forbidden
    bad_author = client.post(
        f"/v1/events/{ev_id}/photo",
        files={"file": ("p.png", b"\x89PNG\r\n\x1a\nabc", "image/png")},
        headers=h2,
    )
    assert bad_author.status_code == 403

    # Invalid MIME type
    bad_type = client.post(
        f"/v1/events/{ev_id}/photo",
        files={"file": ("note.txt", b"hello", "text/plain")},
        headers=h1,
    )
    assert bad_type.status_code == 415

    # Oversized file (test_settings.max_photo_bytes == 1024)
    too_big = client.post(
        f"/v1/events/{ev_id}/photo",
        files={"file": ("big.png", b"x" * 2048, "image/png")},
        headers=h1,
    )
    assert too_big.status_code == 413

    # Missing event
    missing = client.post(
        f"/v1/events/{uuid4()}/photo",
        files={"file": ("p.png", b"abc", "image/png")},
        headers=h1,
    )
    assert missing.status_code == 404

    # Happy path
    png_bytes = b"\x89PNG\r\n\x1a\nsmall-test-png"
    ok = client.post(
        f"/v1/events/{ev_id}/photo",
        files={"file": ("hazard.png", png_bytes, "image/png")},
        headers=h1,
    )
    assert ok.status_code == 200
    body = ok.json()
    assert body["event_id"] == ev_id
    assert body["bytes"] == len(png_bytes)
    photo_path = body["photo_url"].replace("http://testserver", "")
    assert client.get(photo_path).content == png_bytes

    # Event pull now includes payload.photo_url
    pulled = client.get("/v1/sync/pull?cursor=0", headers=h2).json()["events"]
    assert pulled[0]["payload"]["photo_url"] == body["photo_url"]
