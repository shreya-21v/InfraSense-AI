import sys
import math
from pathlib import Path

# Ensure backend root is in sys.path so 'app' can always be imported
_backend_root = Path(__file__).resolve().parent.parent
if str(_backend_root) not in sys.path:
    sys.path.insert(0, str(_backend_root))

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from contextlib import asynccontextmanager

from app.api.routes import (
    assessments,
    cea_context,
    facilities,
    geo_advisory,
    grid,
    grid_assets,
    grid_proximity,
    health,
    infrastructure,
    regulatory_discovery,
)
from app.config import get_settings
from app.db import init_db

settings = get_settings()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="InfraSense AI",
    description=(
        "Preliminary energy, grid-context, and infrastructure feasibility support. "
        "Not an electricity utility or official approval system. "
        "OpenAPI docs: /docs"
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router)
app.include_router(facilities.router)
app.include_router(assessments.router)
app.include_router(infrastructure.router)
app.include_router(grid.router)
app.include_router(grid_assets.router)
app.include_router(grid_proximity.router)
app.include_router(cea_context.router)
app.include_router(geo_advisory.router)
app.include_router(regulatory_discovery.router)


def _json_safe_validation_value(value):
    """Keep rejected NaN/Infinity inputs from breaking 422 JSON serialization."""
    if isinstance(value, BaseException):
        return str(value)
    if isinstance(value, float) and not math.isfinite(value):
        return "non-finite number"
    if isinstance(value, dict):
        return {key: _json_safe_validation_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_json_safe_validation_value(item) for item in value]
    return value


@app.exception_handler(RequestValidationError)
def request_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
    return JSONResponse(
        status_code=422,
        content={"detail": _json_safe_validation_value(exc.errors())},
    )


@app.exception_handler(Exception)
def unhandled_error(_request: Request, exc: Exception) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={
            "detail": "An unexpected server error occurred. No internal traceback is included.",
            "error_type": exc.__class__.__name__,
        },
    )
