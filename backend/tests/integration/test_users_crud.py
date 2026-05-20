"""
Users CRUD tests.

/users is special: current_user_is_resource=True means each user
can only manage their own account. POST /users/ is forbidden (403)
— registration goes through /auth/register/.
"""
from uuid import uuid4


# ------------------------------------------------------------
# POST /users/ — forbidden
# ------------------------------------------------------------

def test_create_user_forbidden(client):
    response = client.post(
        "/users/",
        json={
            "email": f"new_{uuid4().hex}@example.com",
            "password": "testpass123",
            "auth_provider": "local",
        },
    )
    assert response.status_code == 403


# ------------------------------------------------------------
# GET /users/ — returns only own profile
# ------------------------------------------------------------

def test_get_users_returns_own_profile(client, test_user):
    response = client.get("/users/")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["id"] == str(test_user.id)
    assert data[0]["email"] == test_user.email


def test_get_users_does_not_expose_other_users(client, db_session, second_user):
    # second_user exists in DB but client is authenticated as test_user
    response = client.get("/users/")
    assert response.status_code == 200
    ids = [u["id"] for u in response.json()]
    assert str(second_user.id) not in ids


# ------------------------------------------------------------
# GET /users/{id}
# ------------------------------------------------------------

def test_get_own_user(client, test_user):
    response = client.get(f"/users/{test_user.id}")
    assert response.status_code == 200
    data = response.json()
    assert data["id"] == str(test_user.id)
    assert data["email"] == test_user.email
    assert "password" not in data
    assert "password_hash" not in data


def test_get_other_user_forbidden(client, second_user):
    response = client.get(f"/users/{second_user.id}")
    assert response.status_code == 403


def test_get_nonexistent_user_forbidden(client):
    # Any UUID that isn't the current user → 403 (checked before DB lookup)
    response = client.get(f"/users/{uuid4()}")
    assert response.status_code == 403


# ------------------------------------------------------------
# PUT /users/{id}
# ------------------------------------------------------------

def test_update_own_user(client, test_user):
    response = client.put(
        f"/users/{test_user.id}",
        json={"timezone": "Europe/Moscow", "locale": "ru"},
    )
    assert response.status_code == 200
    updated = response.json()
    assert updated["timezone"] == "Europe/Moscow"
    assert updated["locale"] == "ru"
    assert updated["email"] == test_user.email


def test_update_own_user_password(client, test_user):
    response = client.put(
        f"/users/{test_user.id}",
        json={"password": "NewSecurePass999!"},
    )
    assert response.status_code == 200


def test_update_other_user_forbidden(client, second_user):
    response = client.put(
        f"/users/{second_user.id}",
        json={"timezone": "UTC"},
    )
    assert response.status_code == 403


# ------------------------------------------------------------
# DELETE /users/{id}
# ------------------------------------------------------------

def test_delete_own_user(client, test_user):
    response = client.delete(f"/users/{test_user.id}")
    assert response.status_code == 200


def test_delete_other_user_forbidden(client, second_user):
    response = client.delete(f"/users/{second_user.id}")
    assert response.status_code == 403


# ------------------------------------------------------------
# Authentication required (unauth_client)
# ------------------------------------------------------------

def test_users_requires_auth(unauth_client, test_user):
    assert unauth_client.get("/users/").status_code == 401
    assert unauth_client.get(f"/users/{test_user.id}").status_code == 401
    assert unauth_client.put(f"/users/{test_user.id}", json={"locale": "en"}).status_code == 401
    assert unauth_client.delete(f"/users/{test_user.id}").status_code == 401
