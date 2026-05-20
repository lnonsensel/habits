import pytest
from uuid import uuid4
from app.models.enums import AuthProvider
from app.models.user import User


def _make_user(db_session, email_prefix: str) -> User:
    user = User(
        email=f"{email_prefix}_{uuid4().hex[:8]}@example.com",
        password_hash="$2b$12$fakehashfortestingpurposes",
        auth_provider=AuthProvider.LOCAL,
        timezone="UTC",
        locale="en",
    )
    db_session.add(user)
    db_session.commit()
    db_session.refresh(user)
    # Expunge from session so the object stays accessible after session.close().
    # All attributes are already loaded via refresh(), so nothing is lost.
    db_session.expunge(user)
    return user


@pytest.fixture
def test_user(db_session) -> User:
    """Primary user for authenticated requests."""
    return _make_user(db_session, "testuser")


@pytest.fixture
def second_user(db_session) -> User:
    """Second user for ownership / isolation tests."""
    return _make_user(db_session, "second")
