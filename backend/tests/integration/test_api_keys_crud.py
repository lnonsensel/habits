from uuid import uuid4


def _key_payload():
    return {
        "name": f"test-key-{uuid4().hex[:8]}",
        "scopes": {"read": True, "write": False},
    }


# ── Create ───────────────────────────────────────────────────────

def test_create_api_key(client, test_user):
    response = client.post("/api_keys/", json=_key_payload())
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["user_id"] == str(test_user.id)
    assert data["revoked_at"] is None
    assert "id" in data
    assert "created_at" in data


def test_create_api_key_missing_name(client):
    payload = _key_payload()
    payload.pop("name")
    assert client.post("/api_keys/", json=payload).status_code == 422


# ── List ─────────────────────────────────────────────────────────

def test_get_api_keys_empty(client):
    assert client.get("/api_keys/").json() == []


def test_get_api_keys_list(client):
    k1 = client.post("/api_keys/", json=_key_payload()).json()
    k2 = client.post("/api_keys/", json=_key_payload()).json()
    data = client.get("/api_keys/").json()
    assert len(data) == 2
    ids = {d["id"] for d in data}
    assert k1["id"] in ids and k2["id"] in ids


# ── Read one ─────────────────────────────────────────────────────

def test_get_one_api_key(client):
    key_id = client.post("/api_keys/", json=_key_payload()).json()["id"]
    response = client.get(f"/api_keys/{key_id}")
    assert response.status_code == 200
    assert response.json()["id"] == key_id


def test_get_one_api_key_not_found(client):
    assert client.get(f"/api_keys/{uuid4()}").status_code == 404


# ── Update ───────────────────────────────────────────────────────

def test_update_api_key(client):
    key = client.post("/api_keys/", json=_key_payload()).json()
    response = client.put(f"/api_keys/{key['id']}", json={"name": "renamed-key"})
    assert response.status_code == 200
    assert response.json()["name"] == "renamed-key"
    assert response.json()["scopes"] == key["scopes"]


def test_update_api_key_not_found(client):
    assert client.put(f"/api_keys/{uuid4()}", json={"name": "x"}).status_code == 404


# ── Delete ───────────────────────────────────────────────────────

def test_delete_api_key(client):
    key_id = client.post("/api_keys/", json=_key_payload()).json()["id"]
    assert client.delete(f"/api_keys/{key_id}").status_code == 200
    assert client.get(f"/api_keys/{key_id}").status_code == 404


def test_delete_api_key_not_found(client):
    assert client.delete(f"/api_keys/{uuid4()}").status_code == 404


# ── Ownership ────────────────────────────────────────────────────

def test_cannot_read_other_users_key(client, db_session, second_user):
    import hashlib, secrets
    from app.models.api_key import APIKey
    other_key = APIKey(
        user_id=second_user.id,
        name="other-key",
        key_hash=hashlib.sha256(secrets.token_hex(32).encode()).hexdigest(),
    )
    db_session.add(other_key)
    db_session.commit()
    db_session.refresh(other_key)
    assert client.get(f"/api_keys/{other_key.id}").status_code == 403


def test_list_only_own_keys(client, db_session, second_user):
    import hashlib, secrets
    from app.models.api_key import APIKey
    client.post("/api_keys/", json=_key_payload())
    other_key = APIKey(
        user_id=second_user.id,
        name="other-key",
        key_hash=hashlib.sha256(secrets.token_hex(32).encode()).hexdigest(),
    )
    db_session.add(other_key)
    db_session.commit()
    data = client.get("/api_keys/").json()
    assert len(data) == 1


# ── Authentication required ───────────────────────────────────────

def test_api_keys_requires_auth(unauth_client):
    assert unauth_client.get("/api_keys/").status_code == 401
