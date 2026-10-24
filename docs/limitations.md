# Limitations and disclaimers — InfraSense AI

InfraSense AI is a **preliminary decision-support** tool. It is not:

- An electricity utility
- An official engineering approval system
- A substitute for a qualified electrical engineer
- A substitute for legal advice
- Proof of an available electricity connection

## Capacity and connectivity

The application **does not** know site-specific spare transformer capacity, sanctioned load, fault level, or whether a mapped line is electrically connected to the proposed site.

A nearby OpenStreetMap substation is only a **mapped geographic feature**. It is not proof that a connection exists or can be granted.

State-level or national electricity demand from Energy Atlas is **context**, not local spare capacity.

## Data gaps

- OSM coverage varies by region; names and voltages are often missing.
- Overpass public servers can be slow or rate-limit clients.
- Energy Atlas requires an API key; without it, live grid charts are unavailable.
- Phase 1 has **no verified official SEC benchmark library**. User SEC values are labelled user-provided.
- NPP / BEE / Zerowatt / IIPI imports are not in Phase 1.

## Energy estimates

Estimates depend on user inputs. Annual energy divided by 12 is an assumption, not a measured monthly load. Average operating power is **not** peak demand or installed capacity.

## Reports (later phases)

Any future PDF will repeat these limitations. Unavailable sections must stay marked unavailable rather than filled with invented values.
