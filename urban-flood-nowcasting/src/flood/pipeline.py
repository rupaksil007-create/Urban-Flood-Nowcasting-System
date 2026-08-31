"""
Flood Simulation Pipeline — Integration / Orchestration Layer

Wires the existing modules into a single callable pipeline:

    rainfall_mm_hr  (user input)
         │
         ▼
    SCS-CN Runoff Calculation   (src.hydrology.runoff)
         │
         ▼
    Surface Water Accumulation  (src.flood.surface_model)
         │  ← uses synthetic DEM grid dimensions from src.gis.synthetic
         ▼
    Flood Result (dict)  → returned to API / dashboard

DESIGN NOTES:
  1. This module does NOT implement DEM-based flow routing.
  2. This module does NOT implement drainage hydraulics.
  3. This module does NOT implement evacuation routing.
  4. Synthetic GIS data is used for grid dimensions and cell size only.
     All synthetic outputs are clearly tagged.
"""

from datetime import datetime, timezone
from typing import Optional

import numpy as np

from src.config.settings import settings
from src.hydrology.runoff import calculate_scs_runoff
from src.flood.surface_model import (
    SurfaceAccumulationModel,
    convert_meters_to_centimeters,
)
from src.gis.provider import get_gis_provider


def run_flood_pipeline(
    rainfall_mm_hr: float,
    forecast_minutes: int = 60,
    curve_number: Optional[float] = None,
) -> dict:
    """
    Executes the full rainfall → runoff → surface accumulation pipeline
    and returns a structured flood result dictionary.

    Args:
        rainfall_mm_hr: Rainfall intensity in mm/hr (must be >= 0).
        forecast_minutes: Duration over which to accumulate runoff (minutes).
            Must be > 0.  Defaults to 60 (the configured nowcast horizon).
        curve_number: SCS Curve Number to use.  Defaults to the project
            setting (settings.default_curve_number = 92.0 for Sector V).

    Returns:
        dict with keys:
            timestamp          — ISO 8601 UTC timestamp of the simulation run
            rainfall_mm_hr     — input rainfall intensity
            forecast_minutes   — forecast duration used
            curve_number       — SCS Curve Number applied
            runoff_depth_mm    — calculated direct runoff depth (mm)
            max_depth_cm       — maximum surface water depth on the grid (cm)
            mean_depth_cm      — mean surface water depth on the grid (cm)
            high_risk_locations — count of grid cells exceeding 15 cm depth
            grid_shape         — (rows, cols) of the simulation grid
            data_status        — provenance tag

    Raises:
        ValueError: If rainfall_mm_hr < 0 or forecast_minutes <= 0.
        pydantic.ValidationError: If curve_number is out of valid range.
    """
    # ------------------------------------------------------------------
    # 0. Input guards
    # ------------------------------------------------------------------
    if rainfall_mm_hr < 0:
        raise ValueError("rainfall_mm_hr must be non-negative")
    if forecast_minutes <= 0:
        raise ValueError("forecast_minutes must be positive")

    cn = curve_number if curve_number is not None else settings.default_curve_number
    rainfall_depth_mm = rainfall_mm_hr * (forecast_minutes / 60.0)

    # Validate curve number via Pydantic model RunoffInput (raises ValidationError)
    from src.hydrology.models import RunoffInput
    RunoffInput(rainfall_mm=rainfall_depth_mm, curve_number=cn)

    # ------------------------------------------------------------------
    # 2. Get Real GIS Data
    # ------------------------------------------------------------------
    provider = get_gis_provider()
    dem = provider.get_dem()
    n_rows, n_cols = dem.n_rows, dem.n_cols
    cell_area_m2 = dem.cell_size_m ** 2

    # Get Curve Number grid
    from src.gis.provider import gis_status
    if gis_status == "REAL DATA" and curve_number is None:
        cn_grid = provider.get_curve_number_grid()
        cn_array = cn_grid.cn_array
    else:
        # Backward-compatible uniform CN grid
        cn_array = np.full((n_rows, n_cols), cn, dtype=np.float64)

    # ------------------------------------------------------------------
    # 3. Calculate Spatially Distributed Runoff Grid
    # ------------------------------------------------------------------
    S = np.where(cn_array > 0, (25400.0 / cn_array) - 254.0, 0.0)
    Ia = 0.2 * S
    runoff_grid_mm = np.where(
        rainfall_depth_mm > Ia,
        ((rainfall_depth_mm - Ia) ** 2) / (rainfall_depth_mm + 0.8 * S),
        0.0
    )

    # ------------------------------------------------------------------
    # 4. Surface Water Accumulation (with DEM-based flow routing if real mode is active)
    #    We use the configured temporal resolution as the timestep and
    #    accumulate over (forecast_minutes / temporal_resolution) steps.
    # ------------------------------------------------------------------
    timestep_seconds = settings.temporal_resolution_minutes * 60.0
    n_steps = max(1, forecast_minutes // settings.temporal_resolution_minutes)

    # Distribute the total runoff evenly across time steps
    runoff_per_step_mm = runoff_grid_mm / n_steps

    from src.gis.provider import gis_status
    if gis_status == "REAL DATA":
        model = SurfaceAccumulationModel(
            cell_area_m2=cell_area_m2,
            timestep_seconds=timestep_seconds,
            dem_elevation_m=dem.elevation_m,
            cell_size_m=dem.cell_size_m,
        )
    else:
        model = SurfaceAccumulationModel(
            cell_area_m2=cell_area_m2,
            timestep_seconds=timestep_seconds,
        )

    for _ in range(n_steps):
        model.step(runoff_per_step_mm)

    # ------------------------------------------------------------------
    # 5. Extract flood statistics from the accumulated depth grid
    # ------------------------------------------------------------------
    depth_m = model.current_depth_m   # 2D array in metres
    depth_cm = convert_meters_to_centimeters(depth_m)

    max_depth_cm = float(np.max(depth_cm))
    mean_depth_cm = float(np.mean(depth_cm))

    # High-risk threshold: cells with > 15 cm standing water
    HIGH_RISK_THRESHOLD_CM = 15.0
    high_risk_cell_count = int(np.sum(depth_cm > HIGH_RISK_THRESHOLD_CM))

    # Map cell count to a representative location count (each "location"
    # is a cluster of roughly 25 contiguous cells ≈ one city block)
    CELLS_PER_LOCATION = 25
    high_risk_locations = max(
        1 if high_risk_cell_count > 0 else 0,
        high_risk_cell_count // CELLS_PER_LOCATION,
    )

    # ------------------------------------------------------------------
    # 6. Assemble result
    # ------------------------------------------------------------------
    flooded_cell_count = int(np.sum(depth_cm > settings.risk_threshold_safe_cm))
    high_risk_count = int(np.sum(depth_cm > settings.risk_threshold_watch_cm))

    # Calculate average runoff depth (mm) for reporting
    mean_runoff_mm = float(np.mean(runoff_grid_mm))

    # Convert 2D depth grid in cm to JSON-compatible list of lists of floats
    depth_grid_list = [[round(float(val), 2) for val in row] for row in depth_cm]

    bounds = {
        "min_lat": float(dem.study_area.min_lat),
        "max_lat": float(dem.study_area.max_lat),
        "min_lon": float(dem.study_area.min_lon),
        "max_lon": float(dem.study_area.max_lon),
    }

    road_depths = {}
    node_depths = {}
    if gis_status == "REAL DATA":
        lat_span = dem.study_area.max_lat - dem.study_area.min_lat
        lon_span = dem.study_area.max_lon - dem.study_area.min_lon
        
        try:
            roads = provider.get_road_network()
            for seg in roads.segments:
                mid_lat = (seg.start_lat + seg.end_lat) / 2.0
                mid_lon = (seg.start_lon + seg.end_lon) / 2.0
                r = int(((dem.study_area.max_lat - mid_lat) / lat_span) * n_rows) if lat_span > 0 else 0
                c = int(((mid_lon - dem.study_area.min_lon) / lon_span) * n_cols) if lon_span > 0 else 0
                r = max(0, min(n_rows - 1, r))
                c = max(0, min(n_cols - 1, c))
                road_depths[seg.road_id] = round(float(depth_cm[r, c]), 2)
        except Exception as e:
            logger.error(f"Failed to calculate road depths in pipeline: {e}")
            
        try:
            drainage = provider.get_drainage_network()
            for node in drainage.nodes:
                r = int(((dem.study_area.max_lat - node.latitude) / lat_span) * n_rows) if lat_span > 0 else 0
                c = int(((node.longitude - dem.study_area.min_lon) / lon_span) * n_cols) if lon_span > 0 else 0
                r = max(0, min(n_rows - 1, r))
                c = max(0, min(n_cols - 1, c))
                node_depths[node.node_id] = round(float(depth_cm[r, c]), 2)
        except Exception as e:
            logger.error(f"Failed to calculate node depths in pipeline: {e}")

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "rainfall_mm_hr": round(rainfall_mm_hr, 2),
        "forecast_minutes": forecast_minutes,
        "curve_number": cn,
        "runoff_depth_mm": round(mean_runoff_mm, 4),
        "max_depth_cm": round(max_depth_cm, 2),
        "mean_depth_cm": round(mean_depth_cm, 2),
        "flooded_cell_count": flooded_cell_count,
        "high_risk_count": high_risk_count,
        "high_risk_locations": high_risk_locations,
        "grid_shape": [n_rows, n_cols],
        "n_rows": n_rows,
        "n_cols": n_cols,
        "bounds": bounds,
        "depth_grid": depth_grid_list,
        "depth_grid_cm": depth_grid_list,
        "data_status": f"CALCULATED ({dem.data_source})",
        "road_depths": road_depths,
        "node_depths": node_depths,
    }

