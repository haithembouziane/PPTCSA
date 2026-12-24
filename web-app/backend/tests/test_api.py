import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.csv_importer import import_providers_from_file
from app.database import Base, get_db
from app import main as app_main
from app.main import app, configure_triage_model
from app.models import Provider
from orchestrator import PathologyPrediction

CSV_FILE = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "healthcare_providers_stage12_phone_enrichment_batch8.csv"
)


@pytest.fixture()
def isolated_db(tmp_path, monkeypatch):
    """
    Uses TEST_DATABASE_URL (PostgreSQL) when configured, or an isolated temporary
    SQLite database otherwise. Drops all tables and cleans up records after each test.
    """
    test_url = os.getenv("TEST_DATABASE_URL") or f"sqlite:///{tmp_path / 'test_seha_isolated.db'}"
    is_sqlite = test_url.startswith("sqlite")
    connect_args = {"check_same_thread": False, "timeout": 30} if is_sqlite else {}

    engine = create_engine(test_url, connect_args=connect_args, future=True)

    if is_sqlite:
        @event.listens_for(engine, "connect")
        def set_sqlite_pragma(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA journal_mode=WAL;")
            cursor.execute("PRAGMA foreign_keys=ON;")
            cursor.execute("PRAGMA busy_timeout=30000;")
            cursor.close()

    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine, future=True)
    monkeypatch.setattr(app_main, "SessionLocal", TestingSessionLocal)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    yield TestingSessionLocal

    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    engine.dispose()


@pytest.fixture()
def client(isolated_db):
    with TestClient(app) as c:
        yield c


def test_cp1252_csv_import_preserves_2162_records_and_nulls(isolated_db):
    assert CSV_FILE.exists(), f"Missing dataset: {CSV_FILE}"
    db = isolated_db()
    try:
        imported = import_providers_from_file(CSV_FILE, db=db, clear_existing=True)
        assert imported == 2162

        # Row 1 (DZHP-00001): specialty, commune, address, opening_hours are missing -> must stay None
        first = db.query(Provider).filter(Provider.provider_id == "DZHP-00001").first()
        assert first is not None
        assert first.provider_name == 'Cabinet médical Dr: MOKHTAR .KH " MED ASMA'
        assert first.specialty is None
        assert first.commune is None
        assert first.address is None
        assert first.opening_hours is None
        assert first.accepts_appointments is None
        assert first.online_booking is None

        # Row 2 (DZHP-00002): cp1252 French accents preserved accurately
        second = db.query(Provider).filter(Provider.provider_id == "DZHP-00002").first()
        assert second is not None
        assert "Néphrologue et Diabétologue et Cardiologue Échographie" in second.provider_name
        assert second.name_ar is None
    finally:
        db.close()


def test_simulated_request_workflow_and_session_ownership(client, isolated_db):
    db = isolated_db()
    import_providers_from_file(CSV_FILE, db=db, clear_existing=True)
    db.close()

    sess_a = client.post("/api/sessions").json()["session_id"]
    sess_b = client.post("/api/sessions").json()["session_id"]
    provider_id = client.get("/api/providers?limit=1").json()["items"][0]["id"]

    # Missing session_id must be rejected
    assert client.get("/api/appointments").status_code == 401

    # Patient A submits a simulated/pending appointment request
    create_resp = client.post(
        "/api/appointments",
        headers={"X-Session-ID": sess_a},
        json={
            "provider_id": provider_id,
            "patient_name": "Patient A",
            "patient_phone": "0550112233",
            "requested_date": "2026-12-20",
            "requested_time": "10:00",
            "notes": "Demande simulée",
        },
    )
    assert create_resp.status_code == 201
    body = create_resp.json()
    assert body["status"] == "simulated_pending"
    assert body["is_simulated"] is True
    assert body["provider_confirmed"] is False
    req_id = body["id"]

    # Patient A can read history & details
    assert len(client.get("/api/appointments", headers={"X-Session-ID": sess_a}).json()) == 1
    assert client.get(f"/api/appointments/{req_id}", headers={"X-Session-ID": sess_a}).status_code == 200

    # Patient B cannot read or cancel Patient A's request
    assert client.get("/api/appointments", headers={"X-Session-ID": sess_b}).json() == []
    assert client.get(f"/api/appointments/{req_id}", headers={"X-Session-ID": sess_b}).status_code == 403
    assert client.delete(f"/api/appointments/{req_id}", headers={"X-Session-ID": sess_b}).status_code == 403

    # Missing session_id on detail/cancel returns 401
    assert client.get(f"/api/appointments/{req_id}").status_code == 401
    assert client.delete(f"/api/appointments/{req_id}").status_code == 401

    # Patient A cancels their simulated request -> slot reopens
    cancel_resp = client.delete(f"/api/appointments/{req_id}", headers={"X-Session-ID": sess_a})
    assert cancel_resp.status_code == 200
    assert cancel_resp.json()["status"] == "cancelled"

    slots = client.get(f"/api/providers/{provider_id}/slots?date=2026-12-20").json()["slots"]
    assert next(s for s in slots if s["time"] == "10:00")["available"] is True


def test_concurrent_simulated_slot_requests_prevent_double_booking(isolated_db):
    db = isolated_db()
    import_providers_from_file(CSV_FILE, db=db, clear_existing=True)
    db.close()

    with TestClient(app) as setup_client:
        provider_id = setup_client.get("/api/providers?limit=1").json()["items"][0]["id"]
        sessions = [setup_client.post("/api/sessions").json()["session_id"] for _ in range(6)]

    def submit_concurrent(idx_and_session):
        idx, sid = idx_and_session
        with TestClient(app) as worker:
            return worker.post(
                "/api/appointments",
                headers={"X-Session-ID": sid},
                json={
                    "provider_id": provider_id,
                    "patient_name": f"Patient {idx}",
                    "patient_phone": f"05500000{idx:02d}",
                    "requested_date": "2026-12-22",
                    "requested_time": "14:30",
                },
            ).status_code

    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(submit_concurrent, enumerate(sessions)))

    assert statuses.count(201) == 1
    assert statuses.count(409) == 5


def test_triage_turn_returns_model_selected_localized_question(client):
    session_id = client.post("/api/sessions").json()["session_id"]

    def fake_model(features):
        assert features["adp_dlr"] == "None"
        return [
            PathologyPrediction("condition A", 0.5, "consultation", "adp_dlr"),
            PathologyPrediction("condition B", 0.5, "self-care", "adp_dlr"),
        ]

    configure_triage_model(fake_model)
    try:
        response = client.post(
            "/api/triage/turn",
            headers={"X-Session-ID": session_id},
            json={"symptoms": [], "answers": [], "language": "fr"},
        )
    finally:
        configure_triage_model(None)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "question"
    assert body["symptom"] == "adp_dlr"
    assert body["question"] == "Avez-vous des ganglions enflés ou douloureux?"
    assert body["language"] == "fr"
    assert body["answers"] == []
    assert body["outcome"] is None
    assert body["self_care_guidance"] == []


def test_bundled_model_is_ready_and_returns_a_localized_turn(client):
    session_id = client.post("/api/sessions").json()["session_id"]

    response = client.post(
        "/api/triage/turn",
        headers={"X-Session-ID": session_id},
        json={"symptoms": ["fievre"], "answers": [], "language": "fr"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "question"
    assert body["symptom"]
    assert body["question"]
    assert body["language"] == "fr"


def test_triage_turn_requires_a_patient_session(client):
    response = client.post(
        "/api/triage/turn",
        json={"symptoms": [], "answers": [], "language": "ar"},
    )

    assert response.status_code == 401


def test_red_rule_returns_emergency_even_when_model_is_unavailable(client):
    session_id = client.post("/api/sessions").json()["session_id"]
    configure_triage_model(None)

    response = client.post(
        "/api/triage/turn",
        headers={"X-Session-ID": session_id},
        json={"symptoms": ["unresponsiveness"], "answers": [], "language": "ar"},
    )

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "complete"
    assert body["outcome"] == "Emergency"
    assert body["self_care_guidance"] == []


def test_triage_turn_returns_answer_json_and_updates_the_model_features(client):
    session_id = client.post("/api/sessions").json()["session_id"]

    def fake_model(features):
        assert features["adp_dlr"] == "0"
        return [
            {
                "pathology": "condition A",
                "probability": 0.9,
                "severity": "consultation",
                "symptom": None,
            }
        ]

    configure_triage_model(fake_model)
    try:
        response = client.post(
            "/api/triage/turn",
            headers={"X-Session-ID": session_id},
            json={
                "symptoms": [],
                "answers": [
                    {
                        "symptom": "adp_dlr",
                        "value": "no",
                        "language": "fr",
                        "text": "Non",
                    }
                ],
                "language": "fr",
            },
        )
    finally:
        configure_triage_model(None)

    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "complete"
    assert body["outcome"] == "Consultation"
    assert body["answers"] == [
        {
            "symptom": "adp_dlr",
            "value": "no",
            "language": "fr",
            "text": "Non",
        }
    ]
    assert body["self_care_guidance"] == []


def test_self_care_turn_returns_matching_localized_guidance_and_sources(client):
    session_id = client.post("/api/sessions").json()["session_id"]

    configure_triage_model(
        lambda features: [
            PathologyPrediction("condition A", 0.9, "self-care", None)
        ]
    )
    try:
        response = client.post(
            "/api/triage/turn",
            headers={"X-Session-ID": session_id},
            json={"symptoms": ["diarrhee"], "answers": [], "language": "fr"},
        )
    finally:
        configure_triage_model(None)

    assert response.status_code == 200
    body = response.json()
    assert body["outcome"] == "Self-Care"
    assert body["self_care_guidance"][0]["id"] == "diarrhoea-or-nausea"
    assert body["self_care_guidance"][0]["title"] == "Diarrhée ou nausées"
    assert body["self_care_guidance"][0]["sources"][0]["url"] == (
        "https://www.nhs.uk/symptoms/diarrhoea-and-vomiting/"
    )


def test_self_care_turn_without_a_supported_symptom_has_no_specific_guidance(client):
    session_id = client.post("/api/sessions").json()["session_id"]

    configure_triage_model(
        lambda features: [
            PathologyPrediction("condition A", 0.9, "self-care", None)
        ]
    )
    try:
        response = client.post(
            "/api/triage/turn",
            headers={"X-Session-ID": session_id},
            json={"symptoms": ["fievre"], "answers": [], "language": "ar"},
        )
    finally:
        configure_triage_model(None)

    assert response.status_code == 200
    body = response.json()
    assert body["outcome"] == "Self-Care"
    assert body["self_care_guidance"] == []


def test_non_self_care_turn_never_returns_self_care_guidance(client):
    session_id = client.post("/api/sessions").json()["session_id"]

    configure_triage_model(
        lambda features: [
            PathologyPrediction("condition A", 0.9, "consultation", None)
        ]
    )
    try:
        response = client.post(
            "/api/triage/turn",
            headers={"X-Session-ID": session_id},
            json={"symptoms": ["diarrhee"], "answers": [], "language": "dz"},
        )
    finally:
        configure_triage_model(None)

    assert response.status_code == 200
    body = response.json()
    assert body["outcome"] == "Consultation"
    assert body["self_care_guidance"] == []


def test_triage_turn_reports_unconfigured_model(client):
    session_id = client.post("/api/sessions").json()["session_id"]
    configure_triage_model(None)

    response = client.post(
        "/api/triage/turn",
        headers={"X-Session-ID": session_id},
        json={"symptoms": [], "answers": [], "language": "ar"},
    )

    assert response.status_code == 503
    assert response.json()["detail"] == "The probabilistic triage model is not configured."