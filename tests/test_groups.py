from tests.conftest import auth_headers


def test_group_create_qr_and_code_join_location_and_leave(client) -> None:
    leader = auth_headers(client, "+919555555501")
    member = auth_headers(client, "+919555555502")
    outsider = auth_headers(client, "+919555555503")

    created = client.post("/v1/groups", json={"name": "Triund Crew"}, headers=leader)
    assert created.status_code == 201
    group = created.json()
    gid = group["id"]
    assert len(group["members"]) == 1
    assert group["members"][0]["role"] == "leader"
    assert group["qr_payload"].startswith("shikhara://join?token=")

    # Outsider cannot read group before joining.
    assert client.get(f"/v1/groups/{gid}", headers=outsider).status_code == 403

    # Join via QR token (idempotent on repeat).
    j1 = client.post(
        "/v1/groups/join", json={"join_token": group["join_token"]}, headers=member
    )
    assert j1.status_code == 200
    assert len(j1.json()["members"]) == 2

    j2 = client.post(
        "/v1/groups/join", json={"join_code": group["join_code"].lower()}, headers=member
    )
    assert j2.status_code == 200
    assert len(j2.json()["members"]) == 2

    # Invalid code fails with 404.
    assert (
        client.post("/v1/groups/join", json={"join_code": "ZZZZZZ"}, headers=outsider).status_code
        == 404
    )

    # Update member location.
    loc = client.post(
        f"/v1/groups/{gid}/location",
        json={"lat": 32.2519, "lon": 76.3422},
        headers=member,
    )
    assert loc.status_code == 200
    m_row = [m for m in loc.json()["members"] if m["role"] == "member"][0]
    assert m_row["last_lat"] == 32.2519

    # List groups for member.
    my_groups = client.get("/v1/groups", headers=member)
    assert my_groups.status_code == 200
    assert my_groups.json()[0]["member_count"] == 2

    # Member leaves.
    left = client.post(f"/v1/groups/{gid}/leave", headers=member)
    assert left.status_code == 200
    assert client.get(f"/v1/groups/{gid}", headers=member).status_code == 403

    # Leader leaves -> group deactivated.
    assert client.post(f"/v1/groups/{gid}/leave", headers=leader).status_code == 200
    assert client.post("/v1/groups/join", json={"join_code": group["join_code"]}, headers=outsider).status_code == 404
