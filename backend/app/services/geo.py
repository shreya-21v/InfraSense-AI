import math
import re

from pyproj import Geod

WGS84 = Geod(ellps="WGS84")

# OSM voltage tags appear as volts ("220000"), kV ("220 kV"), or semicolon lists.
_VOLTAGE_TOKEN = re.compile(r"([0-9]+(?:\.[0-9]+)?)\s*(kV|kv|KV)?")


def geodesic_distance_m(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Forward geodesic distance in metres. Do not subtract degrees."""
    if any(v is None or (isinstance(v, float) and math.isnan(v)) for v in (lat1, lon1, lat2, lon2)):
        raise ValueError("Coordinates must be finite numbers.")
    _az12, _az21, distance = WGS84.inv(lon1, lat1, lon2, lat2)
    return float(distance)


def parse_osm_voltage_kv(raw: str | None) -> tuple[list[float] | None, list[str]]:
    flags: list[str] = []
    if raw is None or str(raw).strip() == "":
        flags.append("missing_voltage")
        return None, flags

    text = str(raw).strip()
    values_kv: list[float] = []
    for token in re.split(r"[;/,&]+", text):
        token = token.strip()
        if not token:
            continue
        match = _VOLTAGE_TOKEN.search(token.replace(",", ""))
        if not match:
            flags.append("unparseable_voltage_token")
            continue
        number = float(match.group(1))
        unit = match.group(2)
        if unit:
            values_kv.append(number)
        elif number >= 1000:
            values_kv.append(number / 1000.0)
        elif number > 0:
            # Ambiguous small numbers: keep as kV only if already typical kV magnitude
            values_kv.append(number)
            flags.append("voltage_unit_assumed_kv")
    if not values_kv:
        flags.append("unparseable_voltage")
        return None, flags
    return values_kv, flags
