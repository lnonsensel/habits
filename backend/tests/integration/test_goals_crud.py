from uuid import uuid4
from datetime import datetime, timedelta, timezone

from app.models.habit import Habit


# ── DB helper ────────────────────────────────────────────────────

def _db_habit(db_session, user_id) -> str:
    habit = Habit(user_id=user_id, name="Sample Habit", unit="10.0")
    db_session.add(habit)
    db_session.commit()
    db_session.refresh(habit)
    return str(habit.id)


def _goal_payload(habit_id):
    now = datetime.now(timezone.utc)
    return {
        "name": f"goal_{uuid4().hex[:6]}",
        "description": "test goal",
        "habit_id": habit_id,
        "start_date": now.isoformat(),
        "end_date": (now + timedelta(hours=2)).isoformat(),
    }


# ── Create ───────────────────────────────────────────────────────

def test_create_goal(client, db_session, test_user):
    habit_id = _db_habit(db_session, test_user.id)
    payload = _goal_payload(habit_id)
    response = client.post("/goals/", json=payload)
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["name"] == payload["name"]
    assert data["user_id"] == str(test_user.id)
    assert "id" in data
    assert data["archived_at"] is None


def test_create_goal_missing_required_field(client, db_session, test_user):
    habit_id = _db_habit(db_session, test_user.id)
    payload = _goal_payload(habit_id)
    payload.pop("start_date")
    assert client.post("/goals/", json=payload).status_code == 422


# ── List ─────────────────────────────────────────────────────────

def test_get_goals_empty(client):
    assert client.get("/goals/").json() == []


def test_get_goals_list(client, db_session, test_user):
    habit_id = _db_habit(db_session, test_user.id)
    g1 = client.post("/goals/", json=_goal_payload(habit_id)).json()
    g2 = client.post("/goals/", json=_goal_payload(habit_id)).json()
    data = client.get("/goals/").json()
    assert len(data) == 2
    ids = {d["id"] for d in data}
    assert g1["id"] in ids and g2["id"] in ids


# ── Read one ─────────────────────────────────────────────────────

def test_get_one_goal(client, db_session, test_user):
    habit_id = _db_habit(db_session, test_user.id)
    payload = _goal_payload(habit_id)
    goal_id = client.post("/goals/", json=payload).json()["id"]
    response = client.get(f"/goals/{goal_id}")
    assert response.status_code == 200
    assert response.json()["name"] == payload["name"]


def test_get_one_goal_not_found(client):
    assert client.get(f"/goals/{uuid4()}").status_code == 404


# ── Update ───────────────────────────────────────────────────────

def test_update_goal(client, db_session, test_user):
    habit_id = _db_habit(db_session, test_user.id)
    goal_id = client.post("/goals/", json=_goal_payload(habit_id)).json()["id"]
    response = client.put(f"/goals/{goal_id}", json={"name": "New Name", "description": "New Desc"})
    assert response.status_code == 200
    assert response.json()["name"] == "New Name"
    assert response.json()["description"] == "New Desc"


def test_update_goal_not_found(client):
    assert client.put(f"/goals/{uuid4()}", json={"name": "X"}).status_code == 404


# ── Delete ───────────────────────────────────────────────────────

def test_delete_goal(client, db_session, test_user):
    habit_id = _db_habit(db_session, test_user.id)
    goal_id = client.post("/goals/", json=_goal_payload(habit_id)).json()["id"]
    assert client.delete(f"/goals/{goal_id}").status_code == 200
    assert client.get(f"/goals/{goal_id}").status_code == 404


def test_delete_goal_not_found(client):
    assert client.delete(f"/goals/{uuid4()}").status_code == 404


# ── Authentication required ───────────────────────────────────────

def test_goals_requires_auth(unauth_client):
    assert unauth_client.get("/goals/").status_code == 401
