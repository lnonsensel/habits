from uuid import uuid4
from datetime import datetime, timedelta, timezone

from app.models.habit import Habit


def _db_habit(db_session, user_id) -> str:
    habit = Habit(user_id=user_id, name="Sample Habit", unit="10.0")
    db_session.add(habit)
    db_session.commit()
    db_session.refresh(habit)
    return str(habit.id)


def _create_goal(client, db_session, test_user) -> str:
    habit_id = _db_habit(db_session, test_user.id)
    now = datetime.now(timezone.utc)
    resp = client.post("/goals/", json={
        "name": f"goal_{uuid4().hex[:6]}",
        "habit_id": habit_id,
        "start_date": now.isoformat(),
        "end_date": (now + timedelta(hours=2)).isoformat(),
    })
    return resp.json()["id"]


def _record_payload(goal_id):
    return {"goal_id": goal_id, "value": 42, "source": "manual"}


# ── Create ───────────────────────────────────────────────────────

def test_create_goal_record(client, db_session, test_user):
    goal_id = _create_goal(client, db_session, test_user)
    response = client.post("/goal_records/", json=_record_payload(goal_id))
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["goal_id"] == goal_id
    assert data["value"] == 42
    assert data["source"] == "manual"
    assert "id" in data
    assert "created_at" in data


def test_create_goal_record_missing_value(client, db_session, test_user):
    goal_id = _create_goal(client, db_session, test_user)
    payload = _record_payload(goal_id)
    payload.pop("value")
    assert client.post("/goal_records/", json=payload).status_code == 422


# ── List ─────────────────────────────────────────────────────────

def test_get_goal_records_empty(client):
    assert client.get("/goal_records/").json() == []


def test_get_goal_records_list(client, db_session, test_user):
    goal_id = _create_goal(client, db_session, test_user)
    r1 = client.post("/goal_records/", json=_record_payload(goal_id)).json()
    r2 = client.post("/goal_records/", json={**_record_payload(goal_id), "value": 100}).json()
    data = client.get("/goal_records/").json()
    assert len(data) == 2
    ids = {d["id"] for d in data}
    assert r1["id"] in ids and r2["id"] in ids


# ── Read one ─────────────────────────────────────────────────────

def test_get_one_goal_record(client, db_session, test_user):
    goal_id = _create_goal(client, db_session, test_user)
    record_id = client.post("/goal_records/", json=_record_payload(goal_id)).json()["id"]
    response = client.get(f"/goal_records/{record_id}")
    assert response.status_code == 200
    assert response.json()["value"] == 42


def test_get_one_goal_record_not_found(client):
    assert client.get(f"/goal_records/{uuid4()}").status_code == 404


# ── Update ───────────────────────────────────────────────────────

def test_update_goal_record(client, db_session, test_user):
    goal_id = _create_goal(client, db_session, test_user)
    record_id = client.post("/goal_records/", json=_record_payload(goal_id)).json()["id"]
    response = client.put(f"/goal_records/{record_id}", json={"value": 99, "source": "api"})
    assert response.status_code == 200
    assert response.json()["value"] == 99
    assert response.json()["source"] == "api"


def test_update_goal_record_not_found(client):
    assert client.put(f"/goal_records/{uuid4()}", json={"value": 1}).status_code == 404


# ── Delete ───────────────────────────────────────────────────────

def test_delete_goal_record(client, db_session, test_user):
    goal_id = _create_goal(client, db_session, test_user)
    record_id = client.post("/goal_records/", json=_record_payload(goal_id)).json()["id"]
    assert client.delete(f"/goal_records/{record_id}").status_code == 200
    assert client.get(f"/goal_records/{record_id}").status_code == 404


def test_delete_goal_record_not_found(client):
    assert client.delete(f"/goal_records/{uuid4()}").status_code == 404


# ── Authentication required ───────────────────────────────────────

def test_goal_records_requires_auth(unauth_client):
    assert unauth_client.get("/goal_records/").status_code == 401
