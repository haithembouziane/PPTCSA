"""initial schema with simulated appointment requests and strict null preservation

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-16 18:00:00.000000
"""
from typing import Sequence, Union
from alembic import op
import sqlalchemy as sa

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "patient_sessions",
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_active_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("session_id"),
    )

    op.create_table(
        "providers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("provider_id", sa.String(length=64), nullable=False),
        sa.Column("source_id", sa.String(length=128), nullable=True),
        sa.Column("osm_url", sa.Text(), nullable=True),
        sa.Column("provider_name", sa.String(length=255), nullable=True),
        sa.Column("name_fr", sa.String(length=255), nullable=True),
        sa.Column("name_ar", sa.String(length=255), nullable=True),
        sa.Column("name_en", sa.String(length=255), nullable=True),
        sa.Column("operator", sa.String(length=255), nullable=True),
        sa.Column("provider_type", sa.String(length=128), nullable=True),
        sa.Column("specialty", sa.String(length=255), nullable=True),
        sa.Column("specialty_status", sa.String(length=64), nullable=True),
        sa.Column("phone", sa.String(length=128), nullable=True),
        sa.Column("phone_status", sa.String(length=64), nullable=True),
        sa.Column("wilaya", sa.String(length=128), nullable=True),
        sa.Column("wilaya_code", sa.String(length=16), nullable=True),
        sa.Column("commune", sa.String(length=128), nullable=True),
        sa.Column("address", sa.Text(), nullable=True),
        sa.Column("postcode", sa.String(length=32), nullable=True),
        sa.Column("opening_hours", sa.Text(), nullable=True),
        sa.Column("opening_hours_status", sa.String(length=64), nullable=True),
        sa.Column("latitude", sa.String(length=64), nullable=True),
        sa.Column("longitude", sa.String(length=64), nullable=True),
        sa.Column("website", sa.Text(), nullable=True),
        sa.Column("email", sa.String(length=255), nullable=True),
        sa.Column("services", sa.Text(), nullable=True),
        sa.Column("verification_status", sa.String(length=64), nullable=True),
        sa.Column("accepts_appointments", sa.String(length=32), nullable=True),
        sa.Column("online_booking", sa.Boolean(), nullable=True),
        sa.Column("raw_metadata", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("provider_id"),
    )
    op.create_index("ix_providers_provider_id", "providers", ["provider_id"], unique=True)
    op.create_index("ix_providers_provider_name", "providers", ["provider_name"], unique=False)
    op.create_index("ix_providers_specialty", "providers", ["specialty"], unique=False)
    op.create_index("ix_providers_provider_type", "providers", ["provider_type"], unique=False)
    op.create_index("ix_providers_wilaya", "providers", ["wilaya"], unique=False)
    op.create_index("ix_providers_wilaya_code", "providers", ["wilaya_code"], unique=False)
    op.create_index("ix_providers_commune", "providers", ["commune"], unique=False)

    op.create_table(
        "appointment_requests",
        sa.Column("id", sa.String(length=64), nullable=False),
        sa.Column("session_id", sa.String(length=64), nullable=False),
        sa.Column("provider_id", sa.Integer(), nullable=False),
        sa.Column("patient_name", sa.String(length=160), nullable=False),
        sa.Column("patient_phone", sa.String(length=64), nullable=False),
        sa.Column("requested_date", sa.String(length=10), nullable=False),
        sa.Column("requested_time", sa.String(length=5), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("is_simulated", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("provider_confirmed", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["provider_id"], ["providers.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["session_id"], ["patient_sessions.session_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_appointment_requests_session_id", "appointment_requests", ["session_id"], unique=False)
    op.create_index("ix_appointment_requests_provider_id", "appointment_requests", ["provider_id"], unique=False)
    op.create_index("ix_appointment_requests_status", "appointment_requests", ["status"], unique=False)
    op.create_index(
        "uq_active_simulated_slot_request",
        "appointment_requests",
        ["provider_id", "requested_date", "requested_time"],
        unique=True,
        postgresql_where=sa.text("status = 'simulated_pending'"),
        sqlite_where=sa.text("status = 'simulated_pending'"),
    )


def downgrade() -> None:
    op.drop_index("uq_active_simulated_slot_request", table_name="appointment_requests")
    op.drop_table("appointment_requests")
    op.drop_table("providers")
    op.drop_table("patient_sessions")