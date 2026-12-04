from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine, inspect, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.config import get_settings


class Base(DeclarativeBase):
    pass


def _normalize_database_url(url: str) -> str:
    if not url.startswith("sqlite") or ":memory:" in url or url in ("sqlite://", "sqlite:///:memory:"):
        return url
    raw = url.split("sqlite:///")[-1]
    raw_path = Path(raw)
    if raw_path.is_absolute():
        return url

    if raw_path.exists():
        return f"sqlite:///{raw_path.resolve().as_posix()}"

    project_root = Path(__file__).resolve().parent.parent.parent
    backend_dir = Path(__file__).resolve().parent.parent

    candidate_root_data = project_root / "data" / raw_path.name
    if candidate_root_data.exists():
        return f"sqlite:///{candidate_root_data.resolve().as_posix()}"

    candidate_backend = (backend_dir / raw_path).resolve()
    if candidate_backend.exists():
        return f"sqlite:///{candidate_backend.as_posix()}"

    candidate_root = (project_root / raw_path).resolve()
    if candidate_root.exists():
        return f"sqlite:///{candidate_root.as_posix()}"

    return f"sqlite:///{(project_root / 'data' / raw_path.name).resolve().as_posix()}"


def _ensure_sqlite_directory(url: str) -> None:
    if not url.startswith("sqlite") or ":memory:" in url or url in ("sqlite://", "sqlite:///:memory:"):
        return
    # sqlite:///./../data/infrasense.db or sqlite:///C:/path
    raw = url.split("sqlite:///")[-1]
    path = Path(raw)
    if path.parent and str(path.parent) not in {".", ""}:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
        except OSError:
            pass


settings = get_settings()
db_url = _normalize_database_url(settings.database_url)
_ensure_sqlite_directory(db_url)

is_sqlite = db_url.startswith("sqlite")
connect_args = {"check_same_thread": False} if is_sqlite else {}
engine_kwargs = {"connect_args": connect_args, "future": True}

if db_url in ("sqlite://", "sqlite:///:memory:") or ":memory:" in db_url:
    from sqlalchemy.pool import StaticPool

    engine_kwargs["poolclass"] = StaticPool

engine = create_engine(db_url, **engine_kwargs)
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def init_db() -> None:
    from app import models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    ensure_assessment_land_suitability_column(engine)
    ensure_assessment_grid_proximity_column(engine)
    ensure_assessment_grid_screening_column(engine)
    ensure_assessment_facility_snapshot_column(engine)
    migrate_grid_asset_registry(engine)
    migrate_cea_regional_context(engine)


def ensure_assessment_land_suitability_column(database_engine) -> None:
    """Add the Phase 2 JSON column to existing SQLite databases without replacing data."""
    inspector = inspect(database_engine)
    if "assessments" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("assessments")}
    if "land_suitability_json" not in columns:
        with database_engine.begin() as connection:
            connection.execute(text("ALTER TABLE assessments ADD COLUMN land_suitability_json TEXT"))


def ensure_assessment_grid_proximity_column(database_engine) -> None:
    """Add a nullable registered-grid snapshot without rewriting assessments."""
    inspector = inspect(database_engine)
    if "assessments" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("assessments")}
    if "grid_proximity_json" not in columns:
        with database_engine.begin() as connection:
            connection.execute(text("ALTER TABLE assessments ADD COLUMN grid_proximity_json TEXT"))


def ensure_assessment_grid_screening_column(database_engine) -> None:
    """Add the Phase 6.2 evidence snapshot without rewriting historical assessments."""
    inspector = inspect(database_engine)
    if "assessments" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("assessments")}
    if "grid_screening_json" not in columns:
        with database_engine.begin() as connection:
            connection.execute(text("ALTER TABLE assessments ADD COLUMN grid_screening_json TEXT"))


def ensure_assessment_facility_snapshot_column(database_engine) -> None:
    """Add a nullable facility-profile snapshot without rewriting historical assessments."""
    inspector = inspect(database_engine)
    if "assessments" not in inspector.get_table_names():
        return
    columns = {column["name"] for column in inspector.get_columns("assessments")}
    if "facility_snapshot_json" not in columns:
        with database_engine.begin() as connection:
            connection.execute(text("ALTER TABLE assessments ADD COLUMN facility_snapshot_json TEXT"))


def migrate_grid_asset_registry(database_engine) -> None:
    """Create Phase 3 registry tables additively; repeated calls are safe."""
    from app.models.grid_asset import GridAsset, GridAssetObservation

    Base.metadata.create_all(
        bind=database_engine,
        tables=[GridAsset.__table__, GridAssetObservation.__table__],
    )


def migrate_cea_regional_context(database_engine) -> None:
    """Create regional context table additively without touching existing data."""
    from app.models.cea_context import CEARegionalObservation

    Base.metadata.create_all(bind=database_engine, tables=[CEARegionalObservation.__table__])
    inspector = inspect(database_engine)
    if "cea_regional_observations" in inspector.get_table_names():
        columns = {column["name"] for column in inspector.get_columns("cea_regional_observations")}
        additions = {
            "parent_region": "VARCHAR(120)",
            "actual_data_vintage_month": "INTEGER",
            "actual_data_vintage_year": "INTEGER",
            "actual_data_vintage_status": "VARCHAR(30)",
        }
        for name, column_type in additions.items():
            if name not in columns:
                with database_engine.begin() as connection:
                    connection.execute(text(f"ALTER TABLE cea_regional_observations ADD COLUMN {name} {column_type}"))


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
