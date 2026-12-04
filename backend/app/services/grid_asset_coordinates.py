"""Safe helpers for linking normalized grid coordinates to source observations."""

import math

from app.models.grid_asset import GridAsset, GridAssetObservation


def link_coordinate_source_observation(asset: GridAsset, observation: GridAssetObservation) -> None:
    """Link the asset's current point only to a matching, coordinate-bearing observation.

    SQLite cannot add a foreign key from grid_assets back to grid_asset_observations
    without a cyclic table dependency. The nullable soft reference is therefore
    written through this validator and independently checked by proximity readers.
    This helper does not alter either coordinate pair or persist/commit the session.
    """
    if observation.asset_id != asset.id:
        raise ValueError("Coordinate source observation must belong to the same grid asset.")
    if not _valid_pair(observation.observed_latitude, observation.observed_longitude):
        raise ValueError("Coordinate source observation must contain a valid coordinate pair.")
    if observation.coordinate_crs != "EPSG:4326":
        raise ValueError("Coordinate source observation must explicitly declare EPSG:4326.")
    if not _valid_pair(asset.latitude, asset.longitude):
        raise ValueError("Normalized asset must contain a valid coordinate pair before linking provenance.")
    if (
        float(observation.observed_latitude) != float(asset.latitude)
        or float(observation.observed_longitude) != float(asset.longitude)
    ):
        raise ValueError("Observation coordinates must match the normalized asset point before linking lineage.")
    asset.coordinate_source_observation_id = observation.id


def _valid_pair(latitude: object, longitude: object) -> bool:
    if isinstance(latitude, bool) or isinstance(longitude, bool):
        return False
    try:
        lat, lon = float(latitude), float(longitude)
    except (TypeError, ValueError, OverflowError):
        return False
    return math.isfinite(lat) and math.isfinite(lon) and -90 <= lat <= 90 and -180 <= lon <= 180
