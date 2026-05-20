"""
Habits CRUD integration tests.

The client fixture is authenticated as test_user.
user_id is NOT sent in POST bodies — it is injected from the token.
Ownership: all CRUD ops only affect the current user's habits.
"""
from uuid import uuid4

from app.models.habit import Habit


# ── Helper: insert a habit directly into DB for any user ────────

def _db_habit(db_session, user_id, name="DB Habit") -> str:
    habit = Habit(user_id=user_id, name=name, unit="times")
    db_session.add(habit)
    db_session.commit()
    db_session.refresh(habit)
    return str(habit.id)


# ── Create ───────────────────────────────────────────────────────

def test_create_habit(client, test_user):
    response = client.post(
        "/habits/",
        json={"name": "Morning Run", "description": "Run 5 km", "unit": "km", "periodicity": "daily", "target_value": 5},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["name"] == "Morning Run"
    assert data["user_id"] == str(test_user.id)
    assert "id" in data
    assert data["archived_at"] is None


def test_create_habit_missing_required_field(client):
    response = client.post("/habits/", json={"name": "Incomplete"})  # missing unit
    assert response.status_code == 422


# ── List ─────────────────────────────────────────────────────────

def test_get_habits_empty(client):
    response = client.get("/habits/")
    assert response.status_code == 200
    assert response.json() == []


def test_get_habits_list(client):
    h1 = client.post("/habits/", json={"name": "Habit 1", "unit": "times", "periodicity": "daily", "description": "A"}).json()
    h2 = client.post("/habits/", json={"name": "Habit 2", "unit": "hours", "periodicity": "weekly", "description": "B"}).json()
    response = client.get("/habits/")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 2
    ids = [d["id"] for d in data]
    assert h1["id"] in ids
    assert h2["id"] in ids


# ── Read one ─────────────────────────────────────────────────────

def test_get_one_habit(client):
    habit_id = client.post("/habits/", json={"name": "Read book", "unit": "pages", "periodicity": "daily"}).json()["id"]
    response = client.get(f"/habits/{habit_id}")
    assert response.status_code == 200
    assert response.json()["name"] == "Read book"


def test_get_one_habit_not_found(client):
    response = client.get(f"/habits/{uuid4()}")
    assert response.status_code == 404


# ── Update ───────────────────────────────────────────────────────

def test_update_habit(client):
    habit_id = client.post("/habits/", json={"name": "Old Name", "unit": "km", "periodicity": "daily"}).json()["id"]
    response = client.put(f"/habits/{habit_id}", json={"name": "New Name", "target_value": 10})
    assert response.status_code == 200
    updated = response.json()
    assert updated["name"] == "New Name"
    assert updated["target_value"] == 10
    assert updated["unit"] == "km"


def test_update_habit_not_found(client):
    response = client.put(f"/habits/{uuid4()}", json={"name": "X"})
    assert response.status_code == 404


# ── Delete ───────────────────────────────────────────────────────

def test_delete_habit(client):
    habit_id = client.post("/habits/", json={"name": "To Delete", "unit": "times", "periodicity": "daily"}).json()["id"]
    assert client.delete(f"/habits/{habit_id}").status_code == 200
    assert client.get(f"/habits/{habit_id}").status_code == 404


def test_delete_habit_not_found(client):
    assert client.delete(f"/habits/{uuid4()}").status_code == 404


# ── Ownership / isolation ─────────────────────────────────────────

def test_list_only_shows_own_habits(client, db_session, test_user, second_user):
    # test_user creates one habit via API
    client.post("/habits/", json={"name": "My Habit", "unit": "km", "periodicity": "daily"})
    # second_user has a habit inserted directly in DB
    _db_habit(db_session, second_user.id, name="Other Habit")

    response = client.get("/habits/")
    assert response.status_code == 200
    data = response.json()
    assert len(data) == 1
    assert data[0]["name"] == "My Habit"


def test_cannot_read_other_users_habit(client, db_session, second_user):
    other_habit_id = _db_habit(db_session, second_user.id)
    response = client.get(f"/habits/{other_habit_id}")
    assert response.status_code == 403


def test_cannot_update_other_users_habit(client, db_session, second_user):
    other_habit_id = _db_habit(db_session, second_user.id)
    response = client.put(f"/habits/{other_habit_id}", json={"name": "Hijacked"})
    assert response.status_code == 403


def test_cannot_delete_other_users_habit(client, db_session, second_user):
    other_habit_id = _db_habit(db_session, second_user.id)
    response = client.delete(f"/habits/{other_habit_id}")
    assert response.status_code == 403


# ── Authentication required ───────────────────────────────────────

def test_habits_requires_auth(unauth_client):
    assert unauth_client.get("/habits/").status_code == 401
    assert unauth_client.post("/habits/", json={"name": "x", "unit": "y"}).status_code == 401
