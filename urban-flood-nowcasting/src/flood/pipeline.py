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
from src.gis.synthetic import synthetic_dem, _SYNTHETIC_TAG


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

    # ------------------------------------------------------------------
    # 1. Convert rainfall intensity (mm/hr) to depth over forecast window
    # ------------------------------------------------------------------
    rainfall_depth_mm = rainfall_mm_hr * (forecast_minutes / 60.0)

    # ------------------------------------------------------------------
    # 2. SCS-CN Runoff Calculation (reuses existing function)
    # ------------------------------------------------------------------
    runoff_result = calculate_scs_runoff(
        rainfall_mm=rainfall_depth_mm,
        curve_number=cn,
    )

    # ------------------------------------------------------------------
    # 3. Prepare the 2D grid from the synthetic DEM dimensions
    # ------------------------------------------------------------------
    dem = synthetic_dem()  # 50×50 grid, cell_size_m ≈ 46 m
    n_rows, n_cols = dem.n_rows, dem.n_cols
    cell_area_m2 = dem.cell_size_m ** 2

    # Create a uniform runoff grid (lumped CN → same runoff everywhere)
    runoff_grid_mm = np.full(
        (n_rows, n_cols), runoff_result.runoff_mm, dtype=np.float64
    )

    # ------------------------------------------------------------------
    # 4. Surface Water Accumulation (reuses existing model)
    #    We use the configured temporal resolution as the timestep and
    #    accumulate over (forecast_minutes / temporal_resolution) steps.
    # ------------------------------------------------------------------
    timestep_seconds = settings.temporal_resolution_minutes * 60.0
    n_steps = max(1, forecast_minutes // settings.temporal_resolution_minutes)

    # Distribute the total runoff evenly across time steps
    runoff_per_step_mm = runoff_grid_mm / n_steps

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

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "rainfall_mm_hr": round(rainfall_mm_hr, 2),
        "forecast_minutes": forecast_minutes,
        "curve_number": cn,
        "runoff_depth_mm": round(runoff_result.runoff_mm, 4),
        "max_depth_cm": round(max_depth_cm, 2),
        "mean_depth_cm": round(mean_depth_cm, 2),
        "flooded_cell_count": flooded_cell_count,
        "high_risk_count": high_risk_count,
        "high_risk_locations": high_risk_locations,
        "grid_shape": [n_rows, n_cols],
        "data_status": f"CALCULATED (GIS grid: {_SYNTHETIC_TAG})",
    }
