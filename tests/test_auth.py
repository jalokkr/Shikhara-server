def test_health(client) -> None:
    res = client.get("/v1/health")
    assert res.status_code == 200
    assert res.json()["status"] == "ok"


def test_auth_otp_flow(client) -> None:
    req = client.post("/v1/auth/otp/request", json={"phone": "+91 9876543210"})
    assert req.status_code == 200

    bad = client.post("/v1/auth/otp/verify", json={"phone": "+919876543210", "otp": "000000"})
    assert bad.status_code == 401

    ok = client.post("/v1/auth/otp/verify", json={"phone": "+919876543210", "otp": "123456"})
    assert ok.status_code == 200
    body = ok.json()
    assert body["token_type"] == "bearer"
    assert body["access_token"]
    assert body["user"]["phone"] == "+919876543210"


def test_regions_and_manifest_and_static_pack(client) -> None:
    regions = client.get("/v1/regions")
    assert regions.status_code == 200
    items = regions.json()
    assert len(items) == 1
    region_id = items[0]["id"]

    manifest = client.get(f"/v1/regions/{region_id}/manifest")
    assert manifest.status_code == 200
    data = manifest.json()
    assert data["version"] == "1.0.0"
    assert len(data["files"]) >= 1
    file_url = data["files"][0]["url"]
    path_only = file_url.replace("http://testserver", "")
    dl = client.get(path_only)
    assert dl.status_code == 200
    assert len(dl.content) == data["files"][0]["bytes"]
