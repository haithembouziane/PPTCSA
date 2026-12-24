from datetime import datetime, timezone
from typing import Optional
from fastapi import Depends, Header, HTTPException, Query, status
from sqlalchemy.orm import Session
from .database import get_db
from .models import AppointmentRequest, PatientSession


def require_valid_session(
    x_session_id: Optional[str] = Header(default=None, alias="X-Session-ID"),
    session_id: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
) -> PatientSession:
    resolved_id = (x_session_id or session_id or "").strip()
    if not resolved_id:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing required session_id (provide X-Session-ID header or session_id parameter).",
        )

    session_obj = db.query(PatientSession).filter(PatientSession.session_id == resolved_id).first()
    if not session_obj:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired patient session_id.",
        )

    session_obj.last_active_at = datetime.now(timezone.utc)
    db.commit()
    return session_obj


def get_owned_appointment_request(
    request_id: str,
    current_session: PatientSession,
    db: Session,
) -> AppointmentRequest:
    req = db.query(AppointmentRequest).filter(AppointmentRequest.id == request_id).first()
    if not req:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Appointment request not found.",
        )

    if req.session_id != current_session.session_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Access denied: appointment request belongs to another patient session.",
        )

    return req