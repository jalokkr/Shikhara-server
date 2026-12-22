import json
import os
from collections.abc import Generator
from pathlib import Path
from uuid import uuid4

# Set required env vars before importing app modules (no hard-coded prod secrets).
os.environ.setdefault("APP_ENV", "dev")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("JWT_SECRET", "test-only-jwt-secret-key-32-chars-min")
os.environ.setdefault("DEV_OTP_CODE", "123456")
os.environ.setdefault("RATE_LIMIT_PUSH_PER_MINUTE", "30")

import pytest
from fastapi.testclient import TestClient
from geoalchemy2 import Geography
from sqlalchemy import Integer, create_engine, event as sa_event
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.ext.compiler import compiles
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import Settings, get_settings
from app.db.base import Base
from app.db.session import get_db
from app.main import create_app
from app.models import Event, Group, GroupMember, Trip, TripPosition, User  # noqa: F401
from app.services.notifier import ConsoleNotifier


# Allow testing PostgreSQL/PostGIS models against in-memory SQLite in unit tests.
@compiles(JSONB, "sqlite")
def _compile_jsonb_sqlite(type_, compiler, **kw):
    return "JSON"


@compiles(PG_UUID, "sqlite")
def _compile_uuid_sqlite(type_, compiler, **kw):
    return "CHAR(36)"


@compiles(Geography, "sqlite")
def _compile_geography_sqlite(type_, compiler, **kw):
    return "TEXT"


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    packs = Path("static/packs")
    return Settings(
        app_env="dev",
        database_url="sqlite:///:memory:",
        jwt_secret="test-only-jwt-secret-key-32-chars-min",
        dev_otp_code="123456",
        public_base_url="http://testserver",
        family_link_base_url="http://testserver/v1/public/trips",
        sync_max_batch_size=200,
        sync_future_skew_seconds=600,
        rate_limit_push_per_minute=30,
        overdue_check_interval_seconds=60,
        static_packs_dir=str(packs),
        static_media_dir=str(tmp_path / "media"),
        max_photo_bytes=1024,
    )


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @sa_event.listens_for(engine, "connect")
    def _register_sqlite_gis_stubs(dbapi_conn, _record):
        dbapi_conn.create_function("ST_GeogFromText", 1, lambda wkt: wkt)
        dbapi_conn.create_function("ST_AsEWKB", 1, lambda wkt: wkt)
        dbapi_conn.create_function("ST_AsBinary", 1, lambda wkt: wkt)
        dbapi_conn.create_function("AsBinary", 1, lambda wkt: wkt)
        dbapi_conn.create_function("AsEWKB", 1, lambda wkt: wkt)

    # SQLite only auto-increments INTEGER PRIMARY KEY, not BIGINT.
    orig_seq_type = Event.__table__.c.seq.type
    orig_tp_type = TripPosition.__table__.c.id.type

    Event.__table__.c.seq.type = Integer()
    TripPosition.__table__.c.id.type = Integer()
    # Skip PostGIS-only GiST index creation on SQLite.
    saved_indexes = {idx for idx in Event.__table__.indexes if idx.name == "ix_events_geom"}
    Event.__table__.indexes.difference_update(saved_indexes)
    try:
        Base.metadata.create_all(bind=engine)
        TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        session = TestingSession()
        try:
            yield session
        finally:
            session.close()
    finally:
        Event.__table__.c.seq.type = orig_seq_type
        TripPosition.__table__.c.id.type = orig_tp_type
        Event.__table__.indexes.update(saved_indexes)
        engine.dispose()


@pytest.fixture()
def notifier() -> ConsoleNotifier:
    return ConsoleNotifier()


@pytest.fixture()
def client(
    db_session: Session,
    test_settings: Settings,
    notifier: ConsoleNotifier,
) -> Generator[TestClient, None, None]:
    app = create_app(settings=test_settings, notifier=notifier, start_worker=False)

    def override_db():
        yield db_session

    def override_settings():
        return test_settings

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_settings] = override_settings
    with TestClient(app) as tc:
        yield tc


def auth_headers(client: TestClient, phone: str) -> dict[str, str]:
    req = client.post("/v1/auth/otp/request", json={"phone": phone})
    assert req.status_code == 200
    ver = client.post("/v1/auth/otp/verify", json={"phone": phone, "otp": "123456"})
    assert ver.status_code == 200
    token = ver.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def make_event_payload(**overrides) -> dict:
    base = {
        "id": str(uuid4()),
        "type": "REPORT",
        "category": "RIVER_LEVEL",
        "device_id": "dev-1",
        "observed_at": "2026-12-22T10:00:00Z",
        "lat": 32.2432,
        "lon": 76.3213,
        "alt": 2100.0,
        "ref_id": None,
        "payload": {"level": "knee"},
    }
    base.update(overrides)
    return base


def load_confidence_vectors() -> dict:
    path = Path(__file__).parent / "vectors" / "confidence.json"
    return json.loads(path.read_text(encoding="utf-8"))
