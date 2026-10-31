from collections.abc import Generator
from pathlib import Path

from sqlalchemy import create_engine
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


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
