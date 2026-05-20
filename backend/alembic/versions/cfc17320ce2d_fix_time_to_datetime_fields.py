"""Fix Time→DateTime for api_keys, notifications, sessions

Revision ID: cfc17320ce2d
Revises: 632ab30163c5
Create Date: 2026-05-21 00:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "cfc17320ce2d"
down_revision: Union[str, Sequence[str], None] = "632ab30163c5"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # ── api_keys ──────────────────────────────────────────────────
    op.alter_column(
        "api_keys", "expires_at",
        type_=sa.DateTime(timezone=True),
        postgresql_using="expires_at::timestamptz",
        existing_nullable=True,
    )
    op.alter_column(
        "api_keys", "created_at",
        type_=sa.DateTime(timezone=True),
        postgresql_using="(CURRENT_DATE + created_at)::timestamptz",
        existing_nullable=False,
    )
    op.alter_column(
        "api_keys", "revoked_at",
        type_=sa.DateTime(timezone=True),
        postgresql_using="revoked_at::timestamptz",
        existing_nullable=True,
    )

    # ── notifications ─────────────────────────────────────────────
    op.alter_column(
        "notifications", "scheduled_at",
        type_=sa.DateTime(timezone=True),
        postgresql_using="(CURRENT_DATE + scheduled_at)::timestamptz",
        existing_nullable=False,
    )
    op.alter_column(
        "notifications", "sent_at",
        type_=sa.DateTime(timezone=True),
        postgresql_using="sent_at::timestamptz",
        existing_nullable=True,
    )
    op.alter_column(
        "notifications", "created_at",
        type_=sa.DateTime(timezone=True),
        postgresql_using="(CURRENT_DATE + created_at)::timestamptz",
        existing_nullable=True,
    )

    # ── sessions ──────────────────────────────────────────────────
    op.alter_column(
        "sessions", "expires_at",
        type_=sa.DateTime(timezone=True),
        postgresql_using="expires_at::timestamptz",
        existing_nullable=True,
    )
    op.alter_column(
        "sessions", "created_at",
        type_=sa.DateTime(timezone=True),
        postgresql_using="(CURRENT_DATE + created_at)::timestamptz",
        existing_nullable=False,
    )
    op.alter_column(
        "sessions", "revoked_at",
        type_=sa.DateTime(timezone=True),
        postgresql_using="revoked_at::timestamptz",
        existing_nullable=True,
    )


def downgrade() -> None:
    # ── sessions ──────────────────────────────────────────────────
    op.alter_column(
        "sessions", "revoked_at",
        type_=sa.Time(timezone=True),
        postgresql_using="revoked_at::timetz",
        existing_nullable=True,
    )
    op.alter_column(
        "sessions", "created_at",
        type_=sa.Time(timezone=True),
        postgresql_using="revoked_at::timetz",
        existing_nullable=False,
    )
    op.alter_column(
        "sessions", "expires_at",
        type_=sa.Time(timezone=True),
        postgresql_using="expires_at::timetz",
        existing_nullable=True,
    )

    # ── notifications ─────────────────────────────────────────────
    op.alter_column(
        "notifications", "created_at",
        type_=sa.Time(),
        postgresql_using="created_at::time",
        existing_nullable=True,
    )
    op.alter_column(
        "notifications", "sent_at",
        type_=sa.Time(timezone=True),
        postgresql_using="sent_at::timetz",
        existing_nullable=True,
    )
    op.alter_column(
        "notifications", "scheduled_at",
        type_=sa.Time(timezone=True),
        postgresql_using="scheduled_at::timetz",
        existing_nullable=False,
    )

    # ── api_keys ──────────────────────────────────────────────────
    op.alter_column(
        "api_keys", "revoked_at",
        type_=sa.Time(timezone=True),
        postgresql_using="revoked_at::timetz",
        existing_nullable=True,
    )
    op.alter_column(
        "api_keys", "created_at",
        type_=sa.Time(timezone=True),
        postgresql_using="created_at::timetz",
        existing_nullable=False,
    )
    op.alter_column(
        "api_keys", "expires_at",
        type_=sa.Time(timezone=True),
        postgresql_using="expires_at::timetz",
        existing_nullable=True,
    )
