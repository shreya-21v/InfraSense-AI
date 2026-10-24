# Data Sources — InfraSense AI

Inspected before integration. Do not treat a website that publishes PDFs as an API.

## India Energy Atlas

- Developer portal: https://www.energymap.in/developer
- Base URL: `https://api.energymap.in`
- Auth: `X-API-Key` (keys documented as `iea_live_...`)
- Version: `/developer/v1/`
- Inspected endpoints used in Phase 1:
  - `GET /developer/v1/grid/demand/latest`
  - `GET /developer/v1/grid/demand/history?state=&hours=`
  - `GET /developer/v1/grid/frequency/latest`
- Documented health: `https://api.energymap.in/api/health`
- Notes: Trial/Starter may omit `states` in demand/latest. National demand is **not** site capacity.
- Licence / terms: follow Energy Atlas developer terms. Do not commit keys.
- Integration status: **client implemented; live calls only when `ENERGY_ATLAS_API_KEY` is set.**

## OpenStreetMap via Overpass API

- Interpreter (default): https://overpass-api.de/api/interpreter
- Query language: Overpass QL
- Features: `power=substation`, `power=line`, `power=plant`, `power=transformer`
- Attribution: © OpenStreetMap contributors, ODbL
- Usage: small radius, timeout, identifiable User-Agent, no tight polling
- Limitations: incomplete mapping, missing tags, not a connectivity model
- Integration status: **implemented with graceful failure**

## National Power Portal

- https://www.npp.gov.in/publishedReports
- Phase 1: **not imported**. Needs inspection of actual downloadable file schemas in Phase 2.
- Do not treat historical commissioned capacity as current spare capacity.

## Bureau of Energy Efficiency

- https://beeindia.gov.in/
- Phase 1: **no unofficial SEC numbers copied**. Import only after recording exact publication, sector, units, and scope.

## Zerowatt SEC guide

- https://zerowatt.energy/knowledge-centre/sec-guide/
- Phase 1: not loaded as official benchmarks.

## Institute for Industrial Productivity India

- https://www.iipinetwork.org/database/iebp
- Phase 1: not integrated. Contextual recommendations only in later phases with evidence.

## User-provided data

Classified as `user_provided`, `measured`, or `estimated` based on the form field the user selects. Never relabelled as official.
