import os

os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["ENERGY_ATLAS_API_KEY"] = ""

from app.config import get_settings

get_settings.cache_clear()

from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from app.db import Base, SessionLocal, engine, init_db
from app.main import app


@pytest.fixture
def db() -> Generator[Session, None, None]:
    Base.metadata.drop_all(bind=engine)
    init_db()
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture
def client(db: Session) -> Generator[TestClient, None, None]:
    with TestClient(app) as test_client:
        yield test_client
