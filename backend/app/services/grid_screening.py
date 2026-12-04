from datetime import datetime, timezone
from typing import Any

from sqlalchemy.orm import Session

from app.clients.overpass import OSM_DISTANCE_BASIS, OSM_DISTANCE_BASIS_NOTE
from app.models.cea_context import CEARegionalObservation
from app.schemas.cea_context import CEARegionalObservationRead
from app.schemas.grid_proximity import GridProximityResponse
from app.schemas.grid_screening import (
    FacilityPowerContext,
    GridScreeningFinding,
    GridScreeningResult,
    GridScreeningSource,
    OSMInfrastructureObservations,
    RegisteredAssetProximity,
    RegionalElectricityContext,
)
from app.services.grid_proximity import grid_proximity_not_recorded


GRID_DETERMINATION = "Site-specific grid feasibility has not been determined."

LIMITATIONS = [
    GRID_DETERMINATION,
    "CEA state, region, or system observations are context and do not establish local transformer or substation capacity.",
    "OpenStreetMap features are community-mapped observations and do not establish verified assets or electrical connectivity.",
    "Registered-asset proximity is a straight-line geographic measure, not electrical connectivity or connection availability.",
    "Transformer nameplate ratings do not establish current loading or available spare capacity.",
    "Facility power inputs and derived energy estimates are not independently validated demand forecasts.",
    "Source dates and vintages are shown, but no source-freshness threshold is configured; freshness is not certified.",
]


def build_grid_screening(
    db: Session,
    facility: dict[str, Any],
    energy_result: dict[str, Any],
    osm_snapshot: dict[str, Any] | None,
    grid_proximity_snapshot: dict[str, Any] | GridProximityResponse | None,
    *,
    evaluated_at: datetime | None = None,
) -> GridScreeningResult:
    """Aggregate existing assessment evidence without recalculating demand or proximity."""
    now = evaluated_at or datetime.now(timezone.utc)
    power_context = _facility_power_context(facility, energy_result)
    regional = _regional_context(db, facility.get("state"))
    registered = _registered_proximity(grid_proximity_snapshot)
    osm = _osm_observations(osm_snapshot)

    missing: list[str] = []
    if power_context.status in {"unavailable", "zero_recorded"}:
        missing.append("A meaningful facility energy requirement or peak-demand input is unavailable or zero-recorded.")
    elif power_context.status == "partially_available":
        if power_context.energy_status != "available":
            missing.append("A positive energy requirement is unavailable; a peak-demand input alone is not an energy forecast.")
        if power_context.peak_status != "available":
            missing.append("Site-specific peak demand or sanctioned contract demand was not supplied.")

    if not regional.energy_observations:
        missing.append("No unambiguous state-matched CEA Energy observation is available.")
    if not regional.peak_observations:
        missing.append("No unambiguous state-matched CEA Peak observation is available.")

    assets = _proximity_assets(registered.snapshot)
    if registered.status != "evaluated":
        missing.append(
            "No coordinate-valid registered grid assets are available in the stored proximity result; the registry may be empty or its records may lack usable coordinates."
        )
    conflicts = [asset for asset in assets if asset.get("observation_conflict_detected")]
    if conflicts:
        missing.append("One or more nearby registered assets have conflicting source observations.")

    if osm.status in {"not_recorded", "failed"}:
        missing.append("OSM infrastructure retrieval was not recorded or failed; this is distinct from a successful empty result.")
    elif osm.status == "successful_empty":
        missing.append("The OSM query succeeded but returned no power features; this does not prove infrastructure is absent.")

    findings = _build_findings(power_context, regional, registered, osm)
    status = _coverage_status(power_context, regional, registered, osm, bool(conflicts))
    actions = _recommended_actions(power_context, regional, registered, osm, bool(conflicts))

    return GridScreeningResult(
        status=status,
        evaluated_at=now,
        facility_power_context=power_context,
        regional_electricity_context=regional,
        registered_asset_proximity=registered,
        osm_infrastructure_observations=osm,
        findings=findings,
        missing_information=_unique(missing),
        limitations=list(LIMITATIONS),
        recommended_next_actions=actions,
    )


def grid_screening_not_recorded() -> GridScreeningResult:
    """Compatibility response for historical assessments predating this snapshot."""
    proximity = GridProximityResponse.model_validate(grid_proximity_not_recorded())
    return GridScreeningResult(
        status="not_evaluated",
        evaluated_at=None,
        facility_power_context=FacilityPowerContext(
            status="unavailable",
            energy_status="unavailable",
            peak_status="unavailable",
            quality_note="No grid-screening snapshot was recorded for this historical assessment.",
        ),
        regional_electricity_context=RegionalElectricityContext(
            status="unavailable",
            unavailable_reason="No grid-screening snapshot was recorded; historical regional matches are not reconstructed.",
            quality_note="Historical CEA context is not reconstructed from current database state.",
        ),
        registered_asset_proximity=RegisteredAssetProximity(
            status="not_recorded",
            snapshot=proximity,
            quality_note="Registered-grid proximity was not recorded for this historical assessment.",
        ),
        osm_infrastructure_observations=OSMInfrastructureObservations(
            status="not_recorded",
        ),
        findings=[],
        missing_information=["Grid evidence screening was not recorded for this historical assessment."],
        limitations=list(LIMITATIONS),
        recommended_next_actions=[
            "Create a new assessment to evaluate the currently available evidence; this will not reconstruct historical source data."
        ],
    )


def _facility_power_context(
    facility: dict[str, Any], energy: dict[str, Any]
) -> FacilityPowerContext:
    monthly = energy.get("monthly_energy_mwh")
    average = energy.get("average_operating_power_mw")
    peak = energy.get("peak_demand_mw")
    peak_input = facility.get("known_peak_power")
    peak_unit = facility.get("known_peak_power_unit")

    if monthly is None:
        energy_status = "unavailable"
    elif monthly == 0:
        energy_status = "zero_recorded"
    else:
        energy_status = "available"

    if peak_input is None or peak is None:
        peak_status = "unavailable"
    elif peak_input == 0 or peak == 0:
        peak_status = "zero_recorded"
    else:
        peak_status = "available"

    useful = energy_status == "available" or peak_status == "available"
    if energy_status == "available" and peak_status == "available":
        status = "available"
    elif useful:
        status = "partially_available"
    elif energy_status == "zero_recorded" or peak_status == "zero_recorded":
        status = "zero_recorded"
    else:
        status = "unavailable"

    classification = facility.get("monthly_energy_classification")
    if monthly is None and facility.get("known_annual_energy") is not None:
        classification = facility.get("annual_energy_classification")
    provenance = energy.get("provenance") or {}
    notes = ["Facility demand inputs are user-declared and are not independently validated."]
    if energy.get("method") == "user_provided_annual_energy":
        notes.append("Monthly energy reflects the existing annual-energy-divided-by-12 assumption.")
    if energy.get("method") == "user_provided_sec":
        notes.append("Energy is derived from user-provided SEC and production inputs, not an official benchmark.")
    if monthly == 0 or peak == 0:
        notes.append("Zero is preserved as recorded input and is not treated as a meaningful positive requirement.")

    return FacilityPowerContext(
        status=status,
        energy_status=energy_status,
        peak_status=peak_status,
        monthly_energy_mwh=monthly,
        average_operating_power_mw=average,
        peak_demand_mw=peak,
        user_declared_peak_value=peak_input,
        user_declared_peak_unit=peak_unit,
        energy_method=energy.get("method"),
        energy_data_classification=classification or provenance.get("data_classification"),
        energy_provenance=provenance if isinstance(provenance, dict) else {},
        inputs_used=energy.get("inputs_used") or {},
        quality_note=" ".join(notes),
    )


def _regional_context(db: Session, state: Any) -> RegionalElectricityContext:
    requested_state = state.strip() if isinstance(state, str) and state.strip() else None
    if requested_state is None:
        return RegionalElectricityContext(
            status="unavailable",
            unavailable_reason="Facility state is missing; no CEA geography was inferred.",
            quality_note="CEA observations are state/region/system context and require an unambiguous exact state match.",
        )

    state_key = _normalize_state(requested_state)
    rows = db.query(CEARegionalObservation).filter(
        CEARegionalObservation.geography_type == "state"
    ).all()
    matches = [row for row in rows if _normalize_state(row.geography_name) == state_key]
    if not matches:
        return RegionalElectricityContext(
            status="unavailable",
            requested_state=requested_state,
            unavailable_reason="No exact normalized state-name match was found in CEA state observations.",
            quality_note="No aliases, region names, or fuzzy matches were inferred.",
        )

    metric_rows: dict[str, list[CEARegionalObservation]] = {}
    for metric in ("energy", "peak"):
        candidates = [row for row in matches if row.metric_type == metric]
        if not candidates:
            metric_rows[metric] = []
            continue
        latest_period = max((row.reporting_year, row.reporting_month) for row in candidates)
        # Preserve every source revision for the latest period; do not select or rewrite a winner.
        metric_rows[metric] = sorted(
            [row for row in candidates if (row.reporting_year, row.reporting_month) == latest_period],
            key=lambda row: (row.retrieved_at, row.id),
        )

    energy_observations = [CEARegionalObservationRead.model_validate(row) for row in metric_rows["energy"]]
    peak_observations = [CEARegionalObservationRead.model_validate(row) for row in metric_rows["peak"]]
    available_count = bool(energy_observations) + bool(peak_observations)
    status = "available" if available_count == 2 else "partially_available" if available_count else "unavailable"
    return RegionalElectricityContext(
        status=status,
        requested_state=requested_state,
        matched_state=matches[0].geography_name,
        energy_observations=energy_observations,
        peak_observations=peak_observations,
        unavailable_reason=None if available_count else "No state-matched Energy or Peak observation was found.",
        quality_note=(
            "Latest reporting period is selected separately for Energy and Peak. All rows/revisions for each selected period are preserved. "
            "Monthly and cumulative source values, actual vintage, revision, retrieval time, and quality notes remain distinct. "
            "Source freshness is not certified because no recency threshold is configured."
        ),
    )


def _registered_proximity(
    snapshot: dict[str, Any] | GridProximityResponse | None,
) -> RegisteredAssetProximity:
    if snapshot is None:
        snapshot = grid_proximity_not_recorded()
    proximity = snapshot if isinstance(snapshot, GridProximityResponse) else GridProximityResponse.model_validate(snapshot)
    if proximity.status == "not_recorded":
        status = "not_recorded"
        note = "The assessment has no stored registered-grid proximity snapshot."
    elif proximity.status == "insufficient_data":
        status = "insufficient_data"
        note = "No coordinate-valid registered assets were available to evaluate proximity. This may mean an empty registry or records without usable coordinates."
    else:
        status = "evaluated"
        quality_notes = {
            "verified_exact": "The nearest point is explicitly marked verified_exact as an asset point; this does not establish connectivity.",
            "verified_approximate": "The nearest coordinate is marked approximate; distance is indicative only.",
            "representative_point": "The nearest coordinate is a representative point, not an exact asset location; it still contributes to the recorded distance and classification.",
            "unverified": "The nearest coordinate is unverified; it still contributes to the recorded distance and classification.",
            "conflicting_evidence": "The nearest coordinate has unresolved or conflicting lineage evidence and still contributes to the recorded distance and classification.",
            "insufficient_location_evidence": "The nearest coordinate has insufficient location evidence and still contributes to the recorded distance and classification.",
            "not_recorded": "Coordinate provenance or verification for the nearest point is not recorded; it still contributes to the recorded distance and classification.",
            "no_coordinate_valid_assets": "No coordinate-valid registered assets were available.",
        }
        note = (
            "Distances and asset details are copied from the stored registered-grid proximity snapshot. "
            "Verification and source conflicts remain attached to each asset. "
            + quality_notes[proximity.coordinate_evidence_quality]
        )
    return RegisteredAssetProximity(status=status, snapshot=proximity, quality_note=note)


def _osm_observations(snapshot: dict[str, Any] | None) -> OSMInfrastructureObservations:
    if snapshot is None:
        return OSMInfrastructureObservations(status="not_recorded")
    features = []
    for feature in snapshot.get("features") or []:
        if isinstance(feature, dict):
            feature_copy = dict(feature)
            expected_basis = "osm_node_coordinate" if feature_copy.get("osm_type") == "node" else "overpass_bbox_center"
            if feature_copy.get("distance_basis") not in {"osm_node_coordinate", "overpass_bbox_center"}:
                feature_copy["distance_basis"] = expected_basis
            features.append(feature_copy)
        else:
            features.append(feature)
    available = bool(snapshot.get("available"))
    lookup_status = snapshot.get("lookup_status")
    if not available:
        status = "failed"
    elif lookup_status == "partial":
        status = "partial"
    elif features:
        status = "available"
    else:
        status = "successful_empty"
    flags = list((snapshot.get("quality_summary") or {}).get("flags") or [])
    warnings = list(snapshot.get("warnings") or [])
    if status == "successful_empty" and "no_features_in_radius" not in flags:
        flags.append("no_features_in_radius")
    return OSMInfrastructureObservations(
        status=status,
        source_name=snapshot.get("source_name"),
        source_url=snapshot.get("source_url"),
        data_classification="community_mapped_unverified",
        lookup_status=lookup_status,
        retrieved_at=snapshot.get("retrieved_at"),
        requested_at=snapshot.get("requested_at"),
        source_data_timestamp=snapshot.get("source_data_timestamp"),
        search_radius_m=snapshot.get("search_radius_m"),
        distance_type=snapshot.get("distance_type"),
        distance_basis=OSM_DISTANCE_BASIS,
        distance_basis_note=OSM_DISTANCE_BASIS_NOTE,
        features=features,
        warnings=warnings,
        error=snapshot.get("error"),
        quality_flags=_unique(flags),
    )


def _build_findings(
    power: FacilityPowerContext,
    regional: RegionalElectricityContext,
    registered: RegisteredAssetProximity,
    osm: OSMInfrastructureObservations,
) -> list[GridScreeningFinding]:
    findings: list[GridScreeningFinding] = []
    demand_evidence = ["facility_power_context"] if power.status != "unavailable" else []
    demand_source = GridScreeningSource(
        source_type="facility_input",
        source_name="User-submitted facility inputs",
        reporting_period_or_vintage="Assessment-time facility profile",
        quality_notes=[power.quality_note],
    )
    findings.append(GridScreeningFinding(
        code="facility_power_context",
        title="Facility power-demand context",
        outcome="observed" if demand_evidence else "unavailable",
        summary=(
            "Existing energy-service outputs and any user-declared peak demand are summarized; no demand calculation was repeated."
            if demand_evidence else "No usable energy or peak-demand context is present in the assessment snapshot."
        ),
        supporting_evidence=demand_evidence,
        source_information=[demand_source],
        reporting_period_or_vintage="Assessment-time facility profile",
        quality_explanation=power.quality_note,
        limitations=["User input or a deterministic estimate is not an independently validated demand forecast."],
        next_action=None if power.status == "available" else "Provide a measured/design monthly energy requirement and site-specific peak or sanctioned demand.",
    ))

    findings.extend(_cea_findings("energy", regional.energy_observations))
    findings.extend(_cea_findings("peak", regional.peak_observations))

    assets = _proximity_assets(registered.snapshot)
    conflicted = any(asset.get("observation_conflict_detected") for asset in assets)
    asset_sources = _asset_sources(assets)
    findings.append(GridScreeningFinding(
        code="registered_asset_proximity",
        title="Registered grid asset proximity",
        outcome="conflicting" if conflicted else "observed" if assets else "unavailable",
        summary=(
            "Nearby registered assets are shown with their stored verification and provenance; proximity does not establish connectivity."
            if assets else "No nearby coordinate-valid registered assets are available in the stored proximity snapshot."
        ),
        supporting_evidence=["grid_proximity_snapshot"] if assets else [],
        source_information=asset_sources,
        reporting_period_or_vintage="Asset source publication dates and observation retrieval times are preserved per record.",
        quality_explanation=registered.quality_note + (" Conflicting observations are not resolved or selected as authoritative." if conflicted else ""),
        limitations=["Straight-line distance does not establish electrical connectivity, loading, spare capacity, or approval."],
        next_action="Verify asset identity, coordinates, voltage, status, and applicable connection point with the responsible utility." if assets else "Request a utility-confirmed station/feeder candidate and location for the proposed site.",
    ))

    osm_sources = _osm_sources(osm)
    feature_ids = [f"{feature.osm_type}/{feature.osm_id}" for feature in osm.features]
    has_features = bool(osm.features)
    osm_outcome = "observed" if has_features else "unavailable"
    osm_coordinate_notes: list[str] = []
    roles = {feature.coordinate_role for feature in osm.features if feature.coordinate_role}
    if "representative_point" in roles:
        osm_coordinate_notes.append(
            "OSM way/relation coordinates are representative Overpass bounding-box centres, not exact asset locations or nearest boundaries."
        )
    if "mapped_point" in roles:
        osm_coordinate_notes.append("OSM node coordinates are community-mapped points and are not independently verified.")
    if has_features and not roles:
        osm_coordinate_notes.append("This historical OSM snapshot does not record coordinate origin or role.")
    findings.append(GridScreeningFinding(
        code="osm_infrastructure_observations",
        title="Community-mapped infrastructure observations",
        outcome=osm_outcome,
        summary=(
            f"{len(osm.features)} OSM power feature(s) were present in the assessment snapshot. They remain community-mapped and unverified."
            if has_features else "No OSM power feature is available from this snapshot; retrieval status distinguishes an empty result from failure."
        ),
        supporting_evidence=feature_ids,
        source_information=osm_sources,
        reporting_period_or_vintage=osm.source_data_timestamp or osm.retrieved_at,
        quality_explanation=(
            "OSM geometry, tags, distance, retrieval time, and quality flags are preserved. These records are not promoted to official assets. "
            + " ".join(osm_coordinate_notes)
            if has_features else f"OSM snapshot status is {osm.status}; an empty successful result is not proof of absence."
        ),
        limitations=["OSM mapping does not prove current existence, ownership, voltage, energized state, or electrical connectivity."],
        next_action="Corroborate candidate identity and location with the relevant utility before relying on the mapped feature." if has_features else "Use an authorized official utility source; retry retrieval only if the recorded source call failed.",
    ))

    findings.append(GridScreeningFinding(
        code="site_specific_grid_determination",
        title="Site-specific grid feasibility determination",
        outcome="not_established",
        summary=GRID_DETERMINATION,
        supporting_evidence=[],
        source_information=[],
        reporting_period_or_vintage=None,
        quality_explanation="The available data sources do not provide a site-specific utility connection study or confirmed capacity evidence.",
        limitations=["No spare-capacity, connectivity, power-availability, connection-cost, or approval conclusion is made."],
        next_action="Obtain written utility/DISCOM guidance and qualified engineering studies for the proposed connection.",
    ))
    return findings


def _cea_findings(metric: str, observations: list[CEARegionalObservationRead]) -> list[GridScreeningFinding]:
    title = "CEA regional Energy context" if metric == "energy" else "CEA regional Peak context"
    if not observations:
        return [GridScreeningFinding(
            code=f"cea_{metric}_context",
            title=title,
            outcome="unavailable",
            summary=f"No unambiguous state-matched CEA {metric.title()} observation is available.",
            supporting_evidence=[],
            source_information=[],
            reporting_period_or_vintage=None,
            quality_explanation="The facility state was not mapped to a CEA state observation by an exact normalized state-name match.",
            limitations=["No CEA observation is not evidence of local supply or capacity."],
            next_action="Confirm the facility state name or review available CEA reporting periods and geographies.",
        )]
    sources = [_cea_source(observation) for observation in observations]
    periods = sorted({_cea_period(observation) for observation in observations})
    return [GridScreeningFinding(
        code=f"cea_{metric}_context",
        title=title,
        outcome="context_only",
        summary=f"CEA provides state-level {metric} context for {observations[0].geography_name}; it is not local grid capacity.",
        supporting_evidence=[observation.id for observation in observations],
        source_information=sources,
        reporting_period_or_vintage="; ".join(periods),
        quality_explanation=(
            "Source values, units, monthly/cumulative periods, revision, actual data vintage, retrieval time and quality notes are preserved. "
            "All source revisions for the selected latest reporting period are retained. Freshness is not certified."
        ),
        limitations=["State-level CEA context cannot establish site-specific transformer capacity, loading, spare capacity, or connectivity."],
        next_action="Use this only as regional context and seek utility confirmation for the proposed site.",
    )]


def _cea_source(observation: CEARegionalObservationRead) -> GridScreeningSource:
    actual_vintage = (
        f"{observation.actual_data_vintage_year}-{observation.actual_data_vintage_month:02d}"
        if observation.actual_data_vintage_year and observation.actual_data_vintage_month else "unknown"
    )
    period = (
        f"report={observation.reporting_year}-{observation.reporting_month:02d}; "
        f"monthly={observation.reporting_period_start}..{observation.reporting_period_end}; "
        f"cumulative={observation.cumulative_period_start}..{observation.cumulative_period_end}; "
        f"actual_vintage={actual_vintage} ({observation.actual_data_vintage_status or 'unspecified'})"
    )
    return GridScreeningSource(
        source_type="cea_regional_context",
        source_name=observation.source_provider,
        source_record_id=observation.id,
        source_document_name=observation.source_document_name,
        source_reference=observation.source_reference,
        reporting_period_or_vintage=period,
        source_publication_date=observation.source_publication_date.isoformat() if observation.source_publication_date else None,
        retrieved_at=observation.retrieved_at.isoformat(),
        revision_status=observation.revision_status,
        quality_notes=_unique([observation.provenance_notes, observation.quality_notes]),
    )


def _asset_sources(assets: list[dict[str, Any]]) -> list[GridScreeningSource]:
    sources: list[GridScreeningSource] = []
    for asset in assets:
        observations = asset.get("source_observations") or []
        if observations:
            for observation in observations:
                sources.append(GridScreeningSource(
                    source_type="registered_grid_asset",
                    source_name=observation.get("source_provider") or "Unknown provider",
                    source_record_id=observation.get("id") or asset.get("asset_id"),
                    source_document_name=None,
                    source_reference=observation.get("source_reference"),
                    reporting_period_or_vintage=(
                        observation.get("source_as_of_date")
                        or observation.get("source_publication_date")
                        or observation.get("retrieved_at")
                    ),
                    source_publication_date=observation.get("source_publication_date"),
                    source_as_of_date=observation.get("source_as_of_date"),
                    retrieved_at=observation.get("retrieved_at"),
                    coordinate_origin=observation.get("coordinate_origin"),
                    coordinate_role=observation.get("coordinate_role"),
                    coordinate_crs=observation.get("coordinate_crs"),
                    coordinate_accuracy_m=observation.get("coordinate_accuracy_m"),
                    coordinate_accuracy_method=observation.get("coordinate_accuracy_method"),
                    coordinate_verification_status=observation.get("coordinate_verification_status"),
                    coordinate_verification_method=observation.get("coordinate_verification_method"),
                    coordinate_verification_reference=observation.get("coordinate_verification_reference"),
                    coordinate_verified_at=observation.get("coordinate_verified_at"),
                    verification_status=observation.get("verification_status"),
                    quality_notes=list(observation.get("data_quality_notes") or []),
                ))
        else:
            sources.append(GridScreeningSource(
                source_type="registered_grid_asset",
                source_name=asset.get("source_provider") or "Unknown provider",
                source_record_id=asset.get("asset_id"),
                source_reference=asset.get("source_reference"),
                reporting_period_or_vintage=(
                    asset.get("source_as_of_date")
                    or asset.get("source_publication_date")
                    or asset.get("last_observation_at")
                ),
                source_publication_date=asset.get("source_publication_date"),
                source_as_of_date=asset.get("source_as_of_date"),
                retrieved_at=asset.get("last_observation_at") or asset.get("imported_at"),
                coordinate_origin=asset.get("coordinate_origin"),
                coordinate_role=asset.get("coordinate_role"),
                coordinate_crs=asset.get("coordinate_crs"),
                coordinate_accuracy_m=asset.get("coordinate_accuracy_m"),
                coordinate_accuracy_method=asset.get("coordinate_accuracy_method"),
                coordinate_verification_status=asset.get("coordinate_verification_status"),
                coordinate_verification_method=asset.get("coordinate_verification_method"),
                coordinate_verification_reference=asset.get("coordinate_verification_reference"),
                coordinate_verified_at=asset.get("coordinate_verified_at"),
                verification_status=asset.get("verification_status"),
                quality_notes=list(asset.get("data_quality_notes") or []),
            ))
    return sources


def _osm_sources(osm: OSMInfrastructureObservations) -> list[GridScreeningSource]:
    if osm.status == "not_recorded":
        return []
    return [GridScreeningSource(
        source_type="openstreetmap",
        source_name=osm.source_name or "OpenStreetMap via Overpass API",
        source_record_id=None,
        source_reference=osm.source_url,
        reporting_period_or_vintage=osm.source_data_timestamp or osm.retrieved_at,
        retrieved_at=osm.retrieved_at,
        quality_notes=_unique(osm.quality_flags + osm.warnings + ["community_mapped_unverified"]),
    )] + [GridScreeningSource(
        source_type="openstreetmap",
        source_name=feature.source_name or "OpenStreetMap",
        source_record_id=feature.source_identifier or f"{feature.osm_type}/{feature.osm_id}",
        source_reference=osm.source_url,
        reporting_period_or_vintage=feature.retrieved_at or osm.source_data_timestamp,
        retrieved_at=feature.retrieved_at or osm.retrieved_at,
        coordinate_origin=feature.coordinate_origin,
        coordinate_role=feature.coordinate_role,
        coordinate_crs=feature.coordinate_crs,
        coordinate_accuracy_m=feature.coordinate_accuracy_m,
        coordinate_accuracy_method=feature.coordinate_accuracy_method,
        coordinate_verification_status=feature.coordinate_verification_status,
        coordinate_verification_method=feature.coordinate_verification_method,
        coordinate_verification_reference=feature.coordinate_verification_reference,
        coordinate_verified_at=feature.coordinate_verified_at,
        quality_notes=list(feature.quality_flags) + ["community_mapped_unverified"],
    ) for feature in osm.features]


def _proximity_assets(snapshot: GridProximityResponse) -> list[dict[str, Any]]:
    return [
        asset.model_dump(mode="json")
        for category_assets in snapshot.assets_by_category.values()
        for asset in category_assets
    ]


def _coverage_status(
    power: FacilityPowerContext,
    regional: RegionalElectricityContext,
    registered: RegisteredAssetProximity,
    osm: OSMInfrastructureObservations,
    has_conflicts: bool,
) -> str:
    has_any_evidence = (
        power.status in {"available", "partially_available"}
        or bool(regional.energy_observations or regional.peak_observations)
        or registered.status == "evaluated"
        or bool(osm.features)
    )
    if not has_any_evidence:
        return "insufficient_data"
    complete = (
        power.status == "available"
        and regional.status == "available"
        and registered.status == "evaluated"
        and osm.status in {"available", "partial", "successful_empty"}
        and not has_conflicts
    )
    return "evaluated" if complete else "partially_evaluated"


def _recommended_actions(
    power: FacilityPowerContext,
    regional: RegionalElectricityContext,
    registered: RegisteredAssetProximity,
    osm: OSMInfrastructureObservations,
    has_conflicts: bool,
) -> list[str]:
    actions: list[str] = []
    if power.status != "available":
        actions.append("Confirm site-specific energy requirement and peak or sanctioned demand using meter, design, or utility records.")
    if regional.status != "available":
        actions.append("Confirm the facility state and review available CEA state reporting periods; do not substitute regional/national data as local capacity.")
    if registered.status != "evaluated":
        actions.append("Obtain an authorized, coordinate-bearing utility asset record for the relevant supply area, with coordinate type and vintage.")
    if has_conflicts:
        actions.append("Resolve conflicting asset observations with the source custodian before relying on the normalized asset fields.")
    if osm.status in {"not_recorded", "failed", "successful_empty"}:
        actions.append("Treat OSM results as unavailable or empty as reported and consult an authorized utility source for candidate infrastructure.")
    elif osm.features:
        actions.append("Corroborate OSM candidate identities, coordinates, voltage, operator, and status with the relevant utility.")
    actions.extend([
        "Ask the DISCOM or transmission utility for a written site-specific connection and capacity response.",
        "Use a qualified electrical engineer for the required network, load-flow, fault-level, and connection-design studies.",
    ])
    return _unique(actions)


def _cea_period(observation: CEARegionalObservationRead) -> str:
    vintage = (
        f"; actual vintage {observation.actual_data_vintage_year}-{observation.actual_data_vintage_month:02d}"
        if observation.actual_data_vintage_year and observation.actual_data_vintage_month else ""
    )
    return (
        f"{observation.reporting_year}-{observation.reporting_month:02d} "
        f"({observation.revision_status}{vintage})"
    )


def _normalize_state(value: str) -> str:
    return " ".join(value.split()).casefold()


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        cleaned = value.strip() if isinstance(value, str) else ""
        if cleaned and cleaned not in seen:
            seen.add(cleaned)
            result.append(cleaned)
    return result
