from contextlib import asynccontextmanager
from pathlib import Path
import sys
from typing import Optional
from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import or_, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .csv_importer import import_providers_from_file
from .database import SessionLocal, get_db
from .models import AppointmentRequest, PatientSession, Provider
from .schemas import (
    AppointmentRequestCreate,
    AppointmentRequestOut,
    ProviderListResponse,
    ProviderOut,
    ProviderSlotsResponse,
    SessionResponse,
    SimulatedSlotOut,
    TriageTurnRequest,
    TriageTurnResponse,
)
from .security import get_owned_appointment_request, require_valid_session

PROJECT_ROOT = Path(__file__).resolve().parents[3]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from orchestrator import TriageModel, TriageModelUnavailableError, evaluate_turn
from knowledge.self_care import select_self_care_guidance
from .triage_model_adapter import DDXPlusTriageAdapter

DEFAULT_CSV_PATH = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "healthcare_providers_stage12_phone_enrichment_batch8.csv"
)

SIMULATED_DAILY_SLOTS = [
    "09:00",
    "09:30",
    "10:00",
    "10:30",
    "11:00",
    "11:30",
    "14:00",
    "14:30",
    "15:00",
    "15:30",
    "16:00",
]


@asynccontextmanager
async def lifespan(app: FastAPI):
    if triage_model is None:
        configure_triage_model(DDXPlusTriageAdapter())
    db = SessionLocal()
    try:
        if db.query(Provider).count() == 0 and DEFAULT_CSV_PATH.exists():
            import_providers_from_file(
                DEFAULT_CSV_PATH,
                db=db,
                clear_existing=False,
            )
    finally:
        db.close()
    yield


app = FastAPI(title="SehaOrientation API", version="2.0.0", lifespan=lifespan)
triage_model: TriageModel | None = None

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _serialize_request(req: AppointmentRequest) -> AppointmentRequestOut:
    display_name = None
    if req.provider:
        display_name = (
            req.provider.provider_name
            or req.provider.name_fr
            or req.provider.name_ar
            or req.provider.provider_id
        )

    notice = (
        "Simulated / pending appointment request only — NOT confirmed by the healthcare provider. "
        "Please call the facility directly to confirm availability."
        if req.status == "simulated_pending"
        else "Simulated appointment request cancelled by patient."
    )

    return AppointmentRequestOut(
        id=req.id,
        session_id=req.session_id,
        provider_id=req.provider_id,
        provider_name=display_name,
        provider_phone=req.provider.phone if req.provider else None,
        provider_address=req.provider.address if req.provider else None,
        patient_name=req.patient_name,
        patient_phone=req.patient_phone,
        requested_date=req.requested_date,
        requested_time=req.requested_time,
        notes=req.notes,
        status=req.status,
        is_simulated=req.is_simulated,
        provider_confirmed=req.provider_confirmed,
        status_notice=notice,
        created_at=req.created_at,
    )


@app.get("/api/health")
def health_check():
    return {"status": "ok"}


@app.post("/api/sessions", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
def create_patient_session(db: Session = Depends(get_db)):
    session = PatientSession()
    db.add(session)
    db.commit()
    db.refresh(session)
    return SessionResponse(session_id=session.session_id, created_at=session.created_at)


def configure_triage_model(model: TriageModel | None) -> None:
    global triage_model
    if model is not None and not callable(model):
        raise TypeError("The configured triage model must be callable.")
    triage_model = model


@app.post("/api/triage/turn", response_model=TriageTurnResponse)
def create_triage_turn(
    payload: TriageTurnRequest,
    current_session: PatientSession = Depends(require_valid_session),
):
    del current_session
    model = triage_model

    if len({answer.symptom.casefold() for answer in payload.answers}) != len(payload.answers):
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Only one answer per symptom is allowed.",
        )

    present = [*payload.symptoms, *(answer.symptom for answer in payload.answers if answer.value == "yes")]
    absent = [answer.symptom for answer in payload.answers if answer.value == "no"]
    try:
        turn = evaluate_turn(present, absent, payload.language, model)
    except TriageModelUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    except (TypeError, ValueError) as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc

    self_care_guidance = []
    if turn.status == "complete" and turn.outcome == "Self-Care":
        self_care_guidance = select_self_care_guidance(present, payload.language)

    return TriageTurnResponse(
        status=turn.status,
        language=payload.language,
        symptom=turn.symptom,
        question=turn.question,
        outcome=turn.outcome if turn.status == "complete" else None,
        answers=payload.answers,
        self_care_guidance=self_care_guidance,
    )




@app.get("/api/providers/filters")
def get_provider_filters(db: Session = Depends(get_db)):
    wilayas = [
        {"code": r[0], "name": r[1]}
        for r in db.query(Provider.wilaya_code, Provider.wilaya)
        .filter(Provider.wilaya.isnot(None))
        .distinct()
        .order_by(Provider.wilaya_code.asc(), Provider.wilaya.asc())
        .all()
    ]
    communes = [
        r[0]
        for r in db.query(Provider.commune)
        .filter(Provider.commune.isnot(None))
        .distinct()
        .order_by(Provider.commune.asc())
        .all()
    ]
    specialties = [
        r[0]
        for r in db.query(Provider.specialty)
        .filter(Provider.specialty.isnot(None))
        .distinct()
        .order_by(Provider.specialty.asc())
        .all()
    ]
    types = [
        r[0]
        for r in db.query(Provider.provider_type)
        .filter(Provider.provider_type.isnot(None))
        .distinct()
        .order_by(Provider.provider_type.asc())
        .all()
    ]
    return {
        "wilayas": wilayas,
        "communes": communes,
        "specialties": specialties,
        "types": types,
    }


@app.get("/api/providers", response_model=ProviderListResponse)
def list_providers(
    q: Optional[str] = Query(default=None),
    wilaya: Optional[str] = Query(default=None),
    wilaya_code: Optional[str] = Query(default=None),
    commune: Optional[str] = Query(default=None),
    specialty: Optional[str] = Query(default=None),
    provider_type: Optional[str] = Query(default=None),
    has_phone: bool = Query(default=False),
    limit: int = Query(default=40, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    query = db.query(Provider)

    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Provider.provider_name.ilike(term),
                Provider.name_fr.ilike(term),
                Provider.name_ar.ilike(term),
                Provider.specialty.ilike(term),
                Provider.address.ilike(term),
                Provider.commune.ilike(term),
                Provider.wilaya.ilike(term),
                Provider.provider_id.ilike(term),
            )
        )
    if wilaya_code and wilaya_code.strip():
        query = query.filter(Provider.wilaya_code == wilaya_code.strip())
    if wilaya and wilaya.strip():
        query = query.filter(Provider.wilaya.ilike(f"%{wilaya.strip()}%"))
    if commune and commune.strip():
        query = query.filter(Provider.commune.ilike(f"%{commune.strip()}%"))
    if specialty and specialty.strip():
        query = query.filter(Provider.specialty.ilike(f"%{specialty.strip()}%"))
    if provider_type and provider_type.strip():
        query = query.filter(Provider.provider_type.ilike(f"%{provider_type.strip()}%"))
    if has_phone:
        query = query.filter(Provider.phone.isnot(None))

    total = query.count()
    items = query.order_by(Provider.id.asc()).offset(offset).limit(limit).all()
    return ProviderListResponse(total=total, items=[ProviderOut.model_validate(p) for p in items])


@app.get("/api/providers/{provider_id}", response_model=ProviderOut)
def get_provider_detail(provider_id: int, db: Session = Depends(get_db)):
    provider = db.query(Provider).filter(Provider.id == provider_id).first()
    if not provider:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found.")
    return ProviderOut.model_validate(provider)


@app.get("/api/providers/{provider_id}/slots", response_model=ProviderSlotsResponse)
def get_provider_simulated_slots(
    provider_id: int,
    date: str = Query(..., pattern=r"^\d{4}-\d{2}-\d{2}$"),
    db: Session = Depends(get_db),
):
    provider = db.query(Provider).filter(Provider.id == provider_id).first()
    if not provider:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found.")

    reserved_times = {
        row[0]
        for row in db.query(AppointmentRequest.requested_time)
        .filter(
            AppointmentRequest.provider_id == provider_id,
            AppointmentRequest.requested_date == date,
            AppointmentRequest.status == "simulated_pending",
        )
        .all()
    }

    slots = [
        SimulatedSlotOut(
            date=date,
            time=slot_time,
            available=(slot_time not in reserved_times),
            is_simulated=True,
        )
        for slot_time in SIMULATED_DAILY_SLOTS
    ]

    return ProviderSlotsResponse(
        provider_id=provider_id,
        date=date,
        disclaimer=(
            "Simulated time slots for demonstration only. Submitting a request does NOT "
            "confirm a real appointment with this healthcare provider."
        ),
        slots=slots,
    )


@app.post(
    "/api/appointments",
    response_model=AppointmentRequestOut,
    status_code=status.HTTP_201_CREATED,
)
def create_simulated_appointment_request(
    payload: AppointmentRequestCreate,
    current_session: PatientSession = Depends(require_valid_session),
    db: Session = Depends(get_db),
):
    if payload.session_id and payload.session_id.strip() != current_session.session_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Body session_id does not match authenticated X-Session-ID.",
        )

    if payload.requested_time not in SIMULATED_DAILY_SLOTS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid simulated slot time. Allowed slots: {', '.join(SIMULATED_DAILY_SLOTS)}",
        )

    try:
        dialect = db.bind.dialect.name if db.bind else ""
        if dialect == "sqlite":
            db.execute(text("BEGIN IMMEDIATE"))
            provider = db.query(Provider).filter(Provider.id == payload.provider_id).first()
        else:
            # PostgreSQL row-level lock on provider serializes concurrent requests for the same provider
            provider = (
                db.query(Provider)
                .filter(Provider.id == payload.provider_id)
                .with_for_update()
                .first()
            )

        if not provider:
            db.rollback()
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Provider not found.")

        existing = (
            db.query(AppointmentRequest)
            .filter(
                AppointmentRequest.provider_id == payload.provider_id,
                AppointmentRequest.requested_date == payload.requested_date,
                AppointmentRequest.requested_time == payload.requested_time,
                AppointmentRequest.status == "simulated_pending",
            )
            .first()
        )
        if existing:
            db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="This simulated appointment slot already has a pending request.",
            )

        req = AppointmentRequest(
            session_id=current_session.session_id,
            provider_id=payload.provider_id,
            patient_name=payload.patient_name.strip(),
            patient_phone=payload.patient_phone.strip(),
            requested_date=payload.requested_date,
            requested_time=payload.requested_time,
            notes=payload.notes.strip() if payload.notes and payload.notes.strip() else None,
            status="simulated_pending",
            is_simulated=True,
            provider_confirmed=False,
        )
        db.add(req)
        db.commit()
        db.refresh(req)
        return _serialize_request(req)

    except HTTPException:
        raise
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Concurrent request detected: this simulated slot is already reserved.",
        )


@app.get("/api/appointments", response_model=list[AppointmentRequestOut])
def list_session_appointment_requests(
    current_session: PatientSession = Depends(require_valid_session),
    db: Session = Depends(get_db),
):
    requests = (
        db.query(AppointmentRequest)
        .filter(AppointmentRequest.session_id == current_session.session_id)
        .order_by(
            AppointmentRequest.requested_date.desc(),
            AppointmentRequest.requested_time.desc(),
        )
        .all()
    )
    return [_serialize_request(r) for r in requests]


@app.get("/api/appointments/{request_id}", response_model=AppointmentRequestOut)
def get_appointment_request_detail(
    request_id: str,
    current_session: PatientSession = Depends(require_valid_session),
    db: Session = Depends(get_db),
):
    req = get_owned_appointment_request(request_id, current_session, db)
    return _serialize_request(req)


@app.delete("/api/appointments/{request_id}", response_model=AppointmentRequestOut)
@app.post("/api/appointments/{request_id}/cancel", response_model=AppointmentRequestOut)
def cancel_appointment_request(
    request_id: str,
    current_session: PatientSession = Depends(require_valid_session),
    db: Session = Depends(get_db),
):
    req = get_owned_appointment_request(request_id, current_session, db)
    if req.status == "cancelled":
        return _serialize_request(req)

    req.status = "cancelled"
    db.commit()
    db.refresh(req)
    return _serialize_request(req)
