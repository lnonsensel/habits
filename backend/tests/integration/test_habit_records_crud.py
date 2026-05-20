from uuid import uuid4

from app.models.habit import Habit
from app.models.habit_record import HabitRecord


# ── DB helpers ───────────────────────────────────────────────────

def _db_habit(db_session, user_id, name="Test Habit") -> str:
    habit = Habit(user_id=user_id, name=name, unit="times")
    db_session.add(habit)
    db_session.commit()
    db_session.refresh(habit)
    return str(habit.id)


def _db_record(db_session, habit_id, user_id, value=3) -> str:
    record = HabitRecord(habit_id=habit_id, user_id=user_id, value=value)
    db_session.add(record)
    db_session.commit()
    db_session.refresh(record)
    return str(record.id)


# ── Create ───────────────────────────────────────────────────────

def test_create_habit_record(client, db_session, test_user):
    habit_id = _db_habit(db_session, test_user.id)
    response = client.post(
        "/habit_records/",
        json={"habit_id": habit_id, "value": 3, "notes": "Feeling good"},
    )
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["habit_id"] == habit_id
    assert data["user_id"] == str(test_user.id)
    assert data["value"] == 3
    assert data["notes"] == "Feeling good"
    assert "id" in data
    assert "timestamp" in data


def test_create_habit_record_missing_value(client, db_session, test_user):
    habit_id = _db_habit(db_session, test_user.id)
    response = client.post("/habit_records/", json={"habit_id": habit_id, "notes": "no value"})
    assert response.status_code == 422


# ── List ─────────────────────────────────────────────────────────

def test_get_habit_records_empty(client):
    assert client.get("/habit_records/").status_code == 200
    assert client.get("/habit_records/").json() == []


def test_get_habit_records_list(client, db_session, test_user):
    habit_id = _db_habit(db_session, test_user.id)
    r1 = client.post("/habit_records/", json={"habit_id": habit_id, "value": 1}).json()
    r2 = client.post("/habit_records/", json={"habit_id": habit_id, "value": 2}).json()
    data = client.get("/habit_records/").json()
    assert len(data) == 2
    ids = {d["id"] for d in data}
    assert r1["id"] in ids and r2["id"] in ids


# ── Read one ─────────────────────────────────────────────────────

def test_get_one_habit_record(client, db_session, test_user):
    habit_id = _db_habit(db_session, test_user.id)
    record_id = client.post("/habit_records/", json={"habit_id": habit_id, "value": 5}).json()["id"]
    response = client.get(f"/habit_records/{record_id}")
    assert response.status_code == 200
    assert response.json()["value"] == 5


def test_get_one_habit_record_not_found(client):
    assert client.get(f"/habit_records/{uuid4()}").status_code == 404


# ── Update ───────────────────────────────────────────────────────

def test_update_habit_record(client, db_session, test_user):
    habit_id = _db_habit(db_session, test_user.id)
    record_id = client.post("/habit_records/", json={"habit_id": habit_id, "value": 3}).json()["id"]
    response = client.put(f"/habit_records/{record_id}", json={"value": 10, "notes": "Updated"})
    assert response.status_code == 200
    assert response.json()["value"] == 10
    assert response.json()["notes"] == "Updated"


def test_update_habit_record_not_found(client):
    assert client.put(f"/habit_records/{uuid4()}", json={"value": 1}).status_code == 404


# ── Delete ───────────────────────────────────────────────────────

def test_delete_habit_record(client, db_session, test_user):
    habit_id = _db_habit(db_session, test_user.id)
    record_id = client.post("/habit_records/", json={"habit_id": habit_id, "value": 1}).json()["id"]
    assert client.delete(f"/habit_records/{record_id}").status_code == 200
    assert client.get(f"/habit_records/{record_id}").status_code == 404


def test_delete_habit_record_not_found(client):
    assert client.delete(f"/habit_records/{uuid4()}").status_code == 404


# ── Ownership ────────────────────────────────────────────────────

def test_cannot_read_other_users_record(client, db_session, second_user):
    habit_id = _db_habit(db_session, second_user.id)
    record_id = _db_record(db_session, habit_id, second_user.id)
    assert client.get(f"/habit_records/{record_id}").status_code == 403


def test_list_only_own_records(client, db_session, test_user, second_user):
    habit_a = _db_habit(db_session, test_user.id)
    habit_b = _db_habit(db_session, second_user.id)
    client.post("/habit_records/", json={"habit_id": habit_a, "value": 1})
    _db_record(db_session, habit_b, second_user.id, value=99)

    data = client.get("/habit_records/").json()
    assert len(data) == 1
    assert data[0]["value"] == 1


# ── Authentication required ───────────────────────────────────────

def test_habit_records_requires_auth(unauth_client):
    assert unauth_client.get("/habit_records/").status_code == 401
