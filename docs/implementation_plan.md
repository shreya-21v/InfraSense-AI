# Implementation Plan — InfraSense AI

This plan is written for a beginner. We build a **working first version (Phase 1)** before later features such as PDF reports, RAG, and machine learning.

## Workspace state (inspected 2026-10-09)

The workspace `Major_Project` was **empty**. No existing files needed to be preserved. Project files are created at the workspace root (not a nested extra folder) so VS Code can open this folder and run the app immediately.

## What Phase 1 builds

A user can:

1. Start the backend API and the React website.
2. Register a proposed facility (name, type, location, optional energy inputs).
3. See the location on an interactive map.
4. Ask the backend for nearby mapped electricity features from OpenStreetMap (when the Overpass service is reachable).
5. Get a **transparent** energy estimate when enough valid inputs exist.
6. Get a **preliminary screening** that explains rules, evidence, and gaps.
7. See that **site-specific spare grid capacity is never claimed** without evidence.

The app stays usable if Energy Atlas or OpenStreetMap is down: it shows an unavailable state instead of inventing numbers.

## Architecture (simple picture)

```
Browser (React + TypeScript)
    |  HTTP JSON
FastAPI backend (Python)
    |-- SQLite file (facilities + assessments)
    |-- Energy calculator (math, no ML)
    |-- Screening rules (if/then, no ML)
    |-- Overpass client (OpenStreetMap)
    |-- Energy Atlas client (only if API key is set)
```

- **Frontend** never holds API keys. Only the backend talks to Energy Atlas.
- **SQLite** is used for the prototype so you do not need PostgreSQL yet. The database code lives in one module so it can later switch to PostgreSQL/PostGIS.
- **No microservices.** One backend process is enough.

## Decisions (and why)

| Decision | Why |
|---|---|
| SQLite now, PostgreSQL later | Faster local setup on Windows. Spatial indexes come in a later phase. |
| pyproj for distance | Distances must be geodesic (Earth as an ellipsoid), not “degrees subtracted”. pyproj is lighter than GeoPandas on Windows. |
| No official SEC table in Phase 1 | We have not yet imported verified BEE/Zerowatt tables. User-supplied SEC is labelled **user-provided**, never “official benchmark”. |
| No ML in Phase 1 | No suitable labelled dataset has been inspected yet. |
| No RAG in Phase 1 | Document intelligence is Phase 4. Core app must work without an LLM key. |
| Energy Atlas optional | Documented endpoints exist (`/developer/v1/grid/...`) and need `X-API-Key`. Without a key, grid dashboard shows “not configured”. |
| Overpass for OSM | Public Overpass API with a small radius, timeout, and identifiable User-Agent. Nearby mapped features ≠ electrical connection. |

## Phase checklist

| Phase | Focus | Status |
|---|---|---|
| 1 | Working MVP | In Progress |
| 2 | Real-data imports (NPP, BEE, SEC, caching quality) | Not Started |
| 3 | Stronger persistence, PDF/CSV reports | Not Started (basic SQLite starts in Phase 1) |
| 4 | Regulatory RAG | Not Started |
| 5 | ML only if real data justifies it | Not Started |
| 6 | Hardening and deployment | Not Started |

## Phase 1 file map

- `backend/app/` — FastAPI application
- `backend/tests/` — Pytest
- `frontend/` — Vite + React + TypeScript
- `docs/` — Requirements and design
- `data/` — Empty folders for later raw/processed files

## What we will not do in Phase 1

- Claim a site has spare transformer capacity or a sanctioned load.
- Hard-code fake substations as if they were real OSM features.
- Train ML on invented rows.
- Depend on a paid LLM.
- Complete all six phases before the MVP is verified.
