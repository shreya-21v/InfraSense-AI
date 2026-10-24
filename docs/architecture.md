# Architecture — InfraSense AI

## Beginner overview

Think of two programs that talk over HTTP:

1. **Frontend** — the screens you see in the browser.
2. **Backend** — a Python API that validates data, does math, talks to external services, and stores results.

The browser never receives Energy Atlas keys. That is a security rule, not a style choice.

## Modular monolith

One FastAPI process contains modules:

| Module | Responsibility |
|---|---|
| `api/routes` | HTTP endpoints |
| `schemas` | Request/response shapes (Pydantic) |
| `models` | Database tables |
| `services/energy` | Energy formulas |
| `services/screening` | Deterministic rules |
| `services/geo` | Distances, voltage parsing, OSM feature shaping |
| `clients` | External HTTP (Overpass, Energy Atlas) |
| `config` | Environment variables |

## Data flow for an assessment

1. User submits facility form.
2. Frontend `POST /api/facilities`.
3. Frontend `POST /api/assessments` with the new facility id.
4. Backend loads the facility, optionally queries Overpass around the coordinates, optionally fetches state-level Energy Atlas demand **only as context**.
5. Energy service picks a method: user monthly energy → user annual energy → user SEC × production → unavailable.
6. Screening service evaluates rules and **cannot** output “confirmed spare capacity”.
7. Result is stored in SQLite and returned as JSON.
8. UI renders evidence, assumptions, and limitations.

## Geospatial notes

- Coordinates are stored as WGS84 latitude/longitude.
- Distances use `pyproj.Geod` geodesic length.
- Map distances are labelled **straight-line (geodesic)**, never road or electrical-network distance.
- OSM geometries may be points, lines, or polygons. We use a representative point (node location or Overpass `center`) for distance.

## Database (Phase 1)

SQLite file: `data/infrasense.db` (created at runtime).

Tables: `facilities`, `assessments`.

**Migration path to PostgreSQL/PostGIS:** change `DATABASE_URL`, add geometry columns and spatial indexes, run Alembic. Application services should not embed SQLite-specific SQL.

## External systems

### OpenStreetMap / Overpass

- Default interpreter: `https://overpass-api.de/api/interpreter`
- Query: `power=substation|line|plant|transformer` within a radius
- Attribution: © OpenStreetMap contributors (ODbL)
- Failure mode: HTTP 200 with `available: false` and an error message — **no substitute features**

### India Energy Atlas (documented)

- Base URL: `https://api.energymap.in`
- Version prefix: `/developer/v1/`
- Auth: header `X-API-Key`
- Used in Phase 1: `GET /developer/v1/grid/demand/latest`, `GET /developer/v1/grid/frequency/latest`, `GET /developer/v1/grid/demand/history`
- Health (unauthenticated, documented): `https://api.energymap.in/api/health`
- State-level demand is **not** site-specific spare capacity.

## Frontend structure

React Router pages share a layout (sidebar + content). API calls go through `src/services/api.ts` to `http://localhost:8000` (or Vite proxy `/api`).

## What is intentionally absent

- LLM / RAG
- Trained ML models
- Official industrial SEC library
- PDF generation
- User login (local prototype; production auth is documented as future work)
