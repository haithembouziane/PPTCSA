import uuid
from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import relationship
from .database import Base


def generate_uuid() -> str:
    return str(uuid.uuid4())


class PatientSession(Base):
    __tablename__ = "patient_sessions"

    session_id = Column(String(64), primary_key=True, default=generate_uuid)
    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)
    last_active_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    appointment_requests = relationship(
        "AppointmentRequest", back_populates="session", cascade="all, delete-orphan"
    )


class Provider(Base):
    """
    Preserves exact CSV values without inventing missing fields.
    Any missing field in the dataset remains None (NULL).
    """
    __tablename__ = "providers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    provider_id = Column(String(64), unique=True, index=True, nullable=False)
    source_id = Column(String(128), nullable=True)
    osm_url = Column(Text, nullable=True)

    provider_name = Column(String(255), nullable=True, index=True)
    name_fr = Column(String(255), nullable=True)
    name_ar = Column(String(255), nullable=True)
    name_en = Column(String(255), nullable=True)
    operator = Column(String(255), nullable=True)

    provider_type = Column(String(128), nullable=True, index=True)
    specialty = Column(String(255), nullable=True, index=True)
    specialty_status = Column(String(64), nullable=True)

    phone = Column(String(128), nullable=True)
    phone_status = Column(String(64), nullable=True)

    wilaya = Column(String(128), nullable=True, index=True)
    wilaya_code = Column(String(16), nullable=True, index=True)
    commune = Column(String(128), nullable=True, index=True)
    address = Column(Text, nullable=True)
    postcode = Column(String(32), nullable=True)

    opening_hours = Column(Text, nullable=True)
    opening_hours_status = Column(String(64), nullable=True)

    latitude = Column(String(64), nullable=True)
    longitude = Column(String(64), nullable=True)
    website = Column(Text, nullable=True)
    email = Column(String(255), nullable=True)
    services = Column(Text, nullable=True)
    verification_status = Column(String(64), nullable=True)

    # Never auto-populated; remains None unless explicitly verified
    accepts_appointments = Column(String(32), nullable=True)
    online_booking = Column(Boolean, nullable=True)

    raw_metadata = Column(Text, nullable=True)

    appointment_requests = relationship("AppointmentRequest", back_populates="provider")


class AppointmentRequest(Base):
    """
    Represents a clearly labelled SIMULATED / PENDING patient appointment request.
    Because there is no direct clinic integration, requests are NEVER marked as
    confirmed real appointments.
    """
    __tablename__ = "appointment_requests"

    id = Column(String(64), primary_key=True, default=generate_uuid)
    session_id = Column(
        String(64),
        ForeignKey("patient_sessions.session_id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    provider_id = Column(
        Integer,
        ForeignKey("providers.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    patient_name = Column(String(160), nullable=False)
    patient_phone = Column(String(64), nullable=False)
    requested_date = Column(String(10), nullable=False)  # YYYY-MM-DD
    requested_time = Column(String(5), nullable=False)   # HH:MM
    notes = Column(Text, nullable=True)

    # Status values: 'simulated_pending' | 'cancelled'
    status = Column(String(32), default="simulated_pending", nullable=False, index=True)
    is_simulated = Column(Boolean, default=True, nullable=False)
    provider_confirmed = Column(Boolean, default=False, nullable=False)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc), nullable=False)

    session = relationship("PatientSession", back_populates="appointment_requests")
    provider = relationship("Provider", back_populates="appointment_requests")

    __table_args__ = (
        Index(
            "uq_active_simulated_slot_request",
            "provider_id",
            "requested_date",
            "requested_time",
            unique=True,
            postgresql_where=text("status = 'simulated_pending'"),
            sqlite_where=text("status = 'simulated_pending'"),
        ),
    )