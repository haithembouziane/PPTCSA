import csv
import io
import json
from pathlib import Path
from typing import Any, Dict, Optional
from sqlalchemy.orm import Session
from .models import Provider


def _clean_nullable(value: Any) -> Optional[str]:
    """
    Preserves missing/empty values strictly as None without inventing fallback values.
    """
    if value is None:
        return None
    cleaned = str(value).strip()
    return cleaned if cleaned != "" else None


def decode_csv_bytes(raw_bytes: bytes) -> str:
    """
    Decodes CSV bytes preserving Windows-1252 (cp1252) French/accents used in the
    original dataset, with UTF-8-SIG support when UTF-8 files are uploaded.
    """
    try:
        return raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw_bytes.decode("cp1252")


def import_providers_from_csv_bytes(raw_bytes: bytes, db: Session, clear_existing: bool = False) -> int:
    """
    Uses io.StringIO(decoded_text, newline="") and csv.DictReader to handle quoted
    multiline CSV fields accurately without inventing any missing provider attributes.
    """
    decoded_text = decode_csv_bytes(raw_bytes)
    stream = io.StringIO(decoded_text, newline="")
    reader = csv.DictReader(stream)

    if clear_existing:
        db.query(Provider).delete()
        db.commit()

    imported_count = 0
    batch: list[Provider] = []

    for idx, row in enumerate(reader, start=1):
        if not any((v or "").strip() for v in row.values()):
            continue

        csv_provider_id = _clean_nullable(row.get("provider_id")) or f"ROW-{idx:05d}"

        provider = Provider(
            provider_id=csv_provider_id,
            source_id=_clean_nullable(row.get("source_id")),
            osm_url=_clean_nullable(row.get("osm_url")),
            provider_name=_clean_nullable(row.get("provider_name")),
            name_fr=_clean_nullable(row.get("name_fr")),
            name_ar=_clean_nullable(row.get("name_ar")),
            name_en=_clean_nullable(row.get("name_en")),
            operator=_clean_nullable(row.get("operator")),
            provider_type=_clean_nullable(row.get("provider_type")),
            specialty=_clean_nullable(row.get("specialty")),
            specialty_status=_clean_nullable(row.get("specialty_status")),
            phone=_clean_nullable(row.get("phone")),
            phone_status=_clean_nullable(row.get("phone_status")),
            wilaya=_clean_nullable(row.get("wilaya")),
            wilaya_code=_clean_nullable(row.get("wilaya_code")),
            commune=_clean_nullable(row.get("commune")),
            address=_clean_nullable(row.get("address")),
            postcode=_clean_nullable(row.get("postcode")),
            opening_hours=_clean_nullable(row.get("opening_hours")),
            opening_hours_status=_clean_nullable(row.get("opening_hours_status")),
            latitude=_clean_nullable(row.get("latitude")),
            longitude=_clean_nullable(row.get("longitude")),
            website=_clean_nullable(row.get("website")),
            email=_clean_nullable(row.get("email")),
            services=_clean_nullable(row.get("services")),
            verification_status=_clean_nullable(row.get("verification_status")),
            # Never auto-populated:
            accepts_appointments=None,
            online_booking=None,
            raw_metadata=json.dumps(
                {k: _clean_nullable(v) for k, v in row.items() if k},
                ensure_ascii=False,
            ),
        )
        batch.append(provider)
        imported_count += 1

        if len(batch) >= 500:
            db.bulk_save_objects(batch)
            batch.clear()

    if batch:
        db.bulk_save_objects(batch)

    db.commit()
    return imported_count


def import_providers_from_file(csv_path: str | Path, db: Session, clear_existing: bool = False) -> int:
    path = Path(csv_path)
    if not path.exists():
        raise FileNotFoundError(f"CSV file not found: {path}")
    return import_providers_from_csv_bytes(path.read_bytes(), db=db, clear_existing=clear_existing)