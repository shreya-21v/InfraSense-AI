# Testing — InfraSense AI

## Backend (from `backend` folder, venv active)

```powershell
cd C:\Users\shrey\OneDrive\Desktop\Chinnu\Major_Project\backend
..\ .venv\Scripts\Activate.ps1
python -m pytest -q
```

If the venv lives at the project root:

```powershell
cd C:\Users\shrey\OneDrive\Desktop\Chinnu\Major_Project
.\.venv\Scripts\Activate.ps1
cd backend
python -m pytest -q
```

External HTTP is mocked. Tests must not require a live API key.

## Frontend (from `frontend` folder)

```powershell
cd C:\Users\shrey\OneDrive\Desktop\Chinnu\Major_Project\frontend
npm test
```

## What must be covered in Phase 1

- Energy formulas and unit conversion
- Geodesic distance vs known city pair
- Voltage tag parsing
- Screening never claims spare capacity or official approval
- Facility latitude/longitude validation
- API happy path + validation errors
- Overpass / Atlas client failure handling

## Marking requirements Tested

Update `docs/requirements.md` only after the command output shows passing tests.
