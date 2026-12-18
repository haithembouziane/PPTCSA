import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

from app.csv_importer import import_providers_from_file
from app.database import Base, get_db
from app.main import app
from app.models import Provider

CSV_FILE = (
    Path(__file__).resolve().parent.parent
    / "data"
    / "healthcare_providers_stage12_phone_enrichment_batch8.csv"
)


@pytest.fixture()
def isolated_db(tmp_path):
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