def test_register_local_success(client):
    response = client.post(
        "/auth/register/",
        json={
            "email": "test@example.com",
            "password": "secure12345",
            "auth_provider": "local",
            "timezone": "Europe/Moscow",
            "locale": "ru",
        },
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["email"] == "test@example.com"
    assert data["auth_provider"] == "local"
    assert data["timezone"] == "Europe/Moscow"
    assert data["locale"] == "ru"
    assert "id" in data
    assert "created_at" in data
    assert "updated_at" in data
    assert data["last_login_at"] is None
    assert "password" not in data
    assert "password_hash" not in data


def test_register_local_without_password(client):
    response = client.post(
        "/auth/register/",
        json={"email": "test@example.com", "auth_provider": "local", "timezone": "UTC", "locale": "en"},
    )
    assert response.status_code == 422


def test_register_local_with_short_password(client):
    response = client.post(
        "/auth/register/",
        json={"email": "test@example.com", "password": "short", "auth_provider": "local"},
    )
    assert response.status_code == 422


def test_register_duplicate_email(client):
    payload = {"email": "duplicate@example.com", "password": "password123", "auth_provider": "local"}
    client.post("/auth/register/", json=payload)
    response = client.post("/auth/register/", json={**payload, "password": "anotherpass"})
    assert response.status_code == 400
    assert response.json()["detail"] == "User with such email already exists"


def test_register_oauth_provider_without_password(client):
    response = client.post(
        "/auth/register/",
        json={"email": "oauth@example.com", "auth_provider": "google"},
    )
    assert response.status_code == 201
    assert response.json()["auth_provider"] == "google"


def test_register_oauth_with_password(client):
    response = client.post(
        "/auth/register/",
        json={"email": "oauthpass@example.com", "password": "shouldnotbehere", "auth_provider": "google"},
    )
    assert response.status_code == 400
    assert "Password must not be provided" in response.json()["detail"]


def test_register_missing_email(client):
    response = client.post("/auth/register/", json={"password": "somepass", "auth_provider": "local"})
    assert response.status_code == 422


def test_register_invalid_email_format(client):
    response = client.post(
        "/auth/register/",
        json={"email": "notanemail", "password": "validpass123", "auth_provider": "local"},
    )
    assert response.status_code == 422


def test_register_default_timezone_locale(client):
    response = client.post(
        "/auth/register/",
        json={"email": "defaults@example.com", "password": "securepass", "auth_provider": "local"},
    )
    assert response.status_code == 201
    data = response.json()
    assert data["timezone"] == "UTC"
    assert data["locale"] == "en"


# ------------------------------------------------------------
# Login tests
# ------------------------------------------------------------

def test_login_success(client):
    client.post(
        "/auth/register/",
        json={"email": "login_ok@example.com", "password": "validpass123", "auth_provider": "local"},
    )
    response = client.post(
        "/auth/login/",
        json={"email": "login_ok@example.com", "password": "validpass123"},
    )
    assert response.status_code == 200
    data = response.json()

    # TokenResponse shape
    assert "access_token" in data
    assert data["token_type"] == "bearer"
    assert isinstance(data["access_token"], str)
    assert len(data["access_token"]) > 20

    # Embedded user
    user = data["user"]
    assert user["email"] == "login_ok@example.com"
    assert "id" in user
    assert "password" not in data
    assert "password" not in user
    assert "password_hash" not in user


def test_login_token_is_valid_jwt(client):
    """Token should decode to a valid JWT payload with sub claim."""
    import jwt as pyjwt
    import os

    client.post(
        "/auth/register/",
        json={"email": "jwt_check@example.com", "password": "validpass123", "auth_provider": "local"},
    )
    response = client.post(
        "/auth/login/",
        json={"email": "jwt_check@example.com", "password": "validpass123"},
    )
    token = response.json()["access_token"]
    payload = pyjwt.decode(token, os.environ["JWT_SECRET_KEY"], algorithms=["HS256"])
    assert "sub" in payload
    assert "email" in payload
    assert payload["email"] == "jwt_check@example.com"


def test_login_wrong_password(client):
    client.post(
        "/auth/register/",
        json={"email": "login_bad@example.com", "password": "validpass123", "auth_provider": "local"},
    )
    response = client.post(
        "/auth/login/",
        json={"email": "login_bad@example.com", "password": "wrongpassword"},
    )
    assert response.status_code == 401


def test_login_nonexistent_email(client):
    response = client.post(
        "/auth/login/",
        json={"email": "nobody@example.com", "password": "somepassword"},
    )
    assert response.status_code == 401


def test_login_oauth_user_no_password(client):
    client.post(
        "/auth/register/",
        json={"email": "oauth_user@example.com", "auth_provider": "google"},
    )
    response = client.post(
        "/auth/login/",
        json={"email": "oauth_user@example.com", "password": "anypassword"},
    )
    assert response.status_code == 401


def test_login_missing_password_field(client):
    response = client.post("/auth/login/", json={"email": "x@x.com"})
    assert response.status_code == 422
