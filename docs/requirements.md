# Requirement Register — InfraSense AI

Statuses: **Not Started** | **In Progress** | **Implemented** | **Tested** | **Blocked**

A requirement is marked **Tested** only after the listed tests have been run and passed.

## Phase 1 — MVP

| ID | Description | Status | Source files | Tests | Limitations |
|---|---|---|---|---|---|
| REQ-P1-01 | Project structure, docs, env example, gitignore | In Progress | `docs/`, `.env.example`, `.gitignore`, `README.md` | Manual | — |
| REQ-P1-02 | FastAPI app with `/health` | In Progress | `backend/app/main.py`, `backend/app/api/routes/health.py` | `backend/tests/test_api.py` | — |
| REQ-P1-03 | Facility registration with backend validation | In Progress | `backend/app/schemas/facility.py`, `backend/app/api/routes/facilities.py`, `frontend/src/pages/NewFacilityPage.tsx` | `backend/tests/test_validation.py`, frontend form tests | Optional fields may be empty |
| REQ-P1-04 | Interactive map of facility location | In Progress | `frontend/src/components/FacilityMap.tsx` | Manual + frontend tests | OSM tile availability |
| REQ-P1-05 | Nearby OSM infrastructure via Overpass | In Progress | `backend/app/clients/overpass.py`, `backend/app/services/geo.py` | `backend/tests/test_geo.py`, `test_overpass.py` | Public Overpass may throttle; coverage incomplete |
| REQ-P1-06 | Transparent energy estimation | In Progress | `backend/app/services/energy.py` | `backend/tests/test_energy.py` | No official SEC library in Phase 1 |
| REQ-P1-07 | Preliminary screening rules | In Progress | `backend/app/services/screening.py` | `backend/tests/test_screening.py` | Never claims spare capacity |
| REQ-P1-08 | Create/retrieve assessments | In Progress | `backend/app/api/routes/assessments.py` | `backend/tests/test_api.py` | SQLite local file |
| REQ-P1-09 | Frontend–backend integration for assess flow | In Progress | `frontend/src/services/api.ts`, pages | Manual + API tests | — |
| REQ-P1-10 | Grid summary from Energy Atlas when key present | In Progress | `backend/app/clients/energy_atlas.py` | `backend/tests/test_energy_atlas.py` | Blocked without user-supplied key; app still runs |
| REQ-P1-11 | No invented site-specific capacity | In Progress | `backend/app/services/screening.py` | `test_screening.py::test_missing_capacity_never_confirms_spare` | — |
| REQ-P1-12 | README with verified Windows commands | In Progress | `README.md` | Manual after install | Commands verified on this machine where possible |

## Later phases (not in MVP)

| ID | Description | Status |
|---|---|---|
| REQ-P2-01 | Energy Atlas additional documented endpoints + cache quality | Not Started |
| REQ-P2-02 | NPP report import (after file formats are verified) | Not Started |
| REQ-P2-03 | BEE / Zerowatt / IIPI benchmark import with provenance | Not Started |
| REQ-P3-01 | Alembic migrations; PostgreSQL/PostGIS path | Not Started |
| REQ-P3-02 | PDF report + CSV export | Not Started |
| REQ-P3-03 | Assessment comparison UI | Not Started |
| REQ-P4-01 | Document ingestion, chunking, retrieval, LLM optional | Not Started |
| REQ-P5-01 | Justified ML task if real data exists | Not Started |
| REQ-P6-01 | Production security, Docker compose, e2e | Not Started |

## Phase 1 acceptance checklist

- [ ] Frontend starts locally
- [ ] Backend starts locally
- [ ] Frontend calls backend
- [ ] User can enter facility + location
- [ ] Validation works
- [ ] Map shows facility
- [ ] Nearby infrastructure shown when OSM data exists
- [ ] Energy estimate when inputs suffice
- [ ] Missing inputs explained
- [ ] Screening explained
- [ ] No invented site-specific capacity
- [ ] Sources vs estimates distinguished
- [ ] Errors do not crash the whole app
- [ ] Automated tests run
- [ ] README commands documented
- [ ] Limitations documented
