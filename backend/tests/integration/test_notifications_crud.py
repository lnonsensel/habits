"""
Notifications CRUD integration tests.

Key changes from original:
- user_id is injected from token (optional in body, ignored if supplied)
- scheduled_at / sent_at are ISO 8601 datetime strings, not bare time strings
"""
from uuid import uuid4
from datetime import datetime, timezone


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _notification_payload():
    return {
        "channel": "email",
        "event": "goal_completed",
        "scheduled_at": _now_iso(),
        "payload": {"message": "You completed a goal!"},
    }


# ── Create ───────────────────────────────────────────────────────

def test_create_notification(client, test_user):
    response = client.post("/notifications/", json=_notification_payload())
    assert response.status_code == 201, response.text
    data = response.json()
    assert data["channel"] == "email"
    assert data["event"] == "goal_completed"
    assert data["user_id"] == str(test_user.id)
    assert data["retry_count"] == 0
    assert data["sent_at"] is None
    assert "id" in data
    assert "created_at" in data
    assert "scheduled_at" in data


def test_create_notification_missing_channel(client):
    payload = _notification_payload()
    payload.pop("channel")
    assert client.post("/notifications/", json=payload).status_code == 422


def test_create_notification_missing_scheduled_at(client):
    payload = _notification_payload()
    payload.pop("scheduled_at")
    assert client.post("/notifications/", json=payload).status_code == 422


# ── List ─────────────────────────────────────────────────────────

def test_get_notifications_empty(client):
    assert client.get("/notifications/").json() == []


def test_get_notifications_list(client):
    n1 = client.post("/notifications/", json=_notification_payload()).json()
    n2 = client.post("/notifications/", json={**_notification_payload(), "event": "daily_remainder"}).json()
    data = client.get("/notifications/").json()
    assert len(data) == 2
    ids = {d["id"] for d in data}
    assert n1["id"] in ids and n2["id"] in ids


# ── Read one ─────────────────────────────────────────────────────

def test_get_one_notification(client):
    notif_id = client.post("/notifications/", json=_notification_payload()).json()["id"]
    response = client.get(f"/notifications/{notif_id}")
    assert response.status_code == 200
    assert response.json()["channel"] == "email"


def test_get_one_notification_not_found(client):
    assert client.get(f"/notifications/{uuid4()}").status_code == 404


# ── Update ───────────────────────────────────────────────────────

def test_update_notification(client):
    notif_id = client.post("/notifications/", json=_notification_payload()).json()["id"]
    sent_time = _now_iso()
    response = client.put(
        f"/notifications/{notif_id}",
        json={"status": "sent", "sent_at": sent_time, "retry_count": 1},
    )
    assert response.status_code == 200
    updated = response.json()
    assert updated["status"] == "sent"
    assert updated["retry_count"] == 1
    assert updated["sent_at"] is not None


def test_update_notification_not_found(client):
    assert client.put(f"/notifications/{uuid4()}", json={"retry_count": 1}).status_code == 404


# ── Delete ───────────────────────────────────────────────────────

def test_delete_notification(client):
    notif_id = client.post("/notifications/", json=_notification_payload()).json()["id"]
    assert client.delete(f"/notifications/{notif_id}").status_code == 200
    assert client.get(f"/notifications/{notif_id}").status_code == 404


def test_delete_notification_not_found(client):
    assert client.delete(f"/notifications/{uuid4()}").status_code == 404


# ── Ownership ────────────────────────────────────────────────────

def test_only_own_notifications_listed(client, db_session, test_user, second_user):
    from app.models.notification import Notification
    from app.models.enums import NotificationChannel, NotificationEvent, NotificationStatus
    from datetime import timezone

    client.post("/notifications/", json=_notification_payload())

    other = Notification(
        user_id=second_user.id,
        channel=NotificationChannel.EMAIL,
        event=NotificationEvent.GOAL_COMPLETED,
        payload={},
        status=NotificationStatus.PENDING,
        scheduled_at=datetime.now(timezone.utc),
    )
    db_session.add(other)
    db_session.commit()

    data = client.get("/notifications/").json()
    assert len(data) == 1
    assert data[0]["user_id"] == str(test_user.id)


# ── Authentication required ───────────────────────────────────────

def test_notifications_requires_auth(unauth_client):
    assert unauth_client.get("/notifications/").status_code == 401
