from pydantic import BaseModel, Field
from typing import List, Optional
from fastapi import APIRouter, Query, Body
from fastapi.responses import JSONResponse

from src.flood.pipeline import run_flood_pipeline
from src.flood.engine import NowcastSimulationEngine
from src.gis.provider import get_gis_provider

router = APIRouter()


class FloodSimulationRequest(BaseModel):
    """Request payload for multi-timestep flood nowcasting simulation."""
    rainfall_forecast: Optional[List[float]] = Field(
        default=None,
        description="Optional list of rainfall intensities (mm/hr) per timestep"
    )
    rainfall_mm_hr: Optional[float] = Field(
        default=45.0,
        ge=0.0,
        description="Fallback constant rainfall intensity in mm/hr"
    )
    forecast_minutes: int = Field(
        default=180,
        gt=0,
        le=360,
        description="Forecast duration in minutes (default 180 = 3h)"
    )
    timestep_minutes: int = Field(
        default=15,
        gt=0,
        le=60,
        description="Simulation timestep interval in minutes (default 15m)"
    )
    curve_number: Optional[float] = Field(
        default=None,
        gt=0.0,
        le=100.0,
        description="Optional SCS Curve Number override"
    )


@router.get("/health")
def api_health():
    """
    Health check endpoint under the /api prefix.
    """
    return {
        "status": "healthy",
        "hydrology_configured": True,
        "drainage_configured": True,
        "flood_model_configured": True,
        "routing_configured": True
    }


@router.get("/flood/current")
def get_current_flood(
    rainfall_mm_hr: float = Query(
        default=45.0,
        ge=0.0,
        description="Rainfall intensity in mm/hr (must be >= 0)",
    ),
    forecast_minutes: int = Query(
        default=60,
        gt=0,
        description="Forecast duration in minutes (must be > 0)",
    ),
):
    """
    Runs the real rainfall → runoff → surface-water-accumulation pipeline
    and returns calculated flood statistics.

    Query Parameters:
        rainfall_mm_hr:   Rainfall intensity in mm/hr (default 45.0).
        forecast_minutes: Forecast window in minutes (default 60).

    Returns:
        JSON with: timestamp, rainfall_mm_hr, forecast_minutes, curve_number,
        runoff_depth_mm, max_depth_cm, mean_depth_cm, high_risk_locations,
        grid_shape, data_status.
    """
    try:
        result = run_flood_pipeline(
            rainfall_mm_hr=rainfall_mm_hr,
            forecast_minutes=forecast_minutes,
        )
        return result
    except (ValueError, Exception) as exc:
        return JSONResponse(
            status_code=400,
            content={"error": str(exc)},
        )


@router.post("/flood/simulate")
def post_simulate_flood(payload: FloodSimulationRequest = Body(...)):
    """
    Executes a multi-timestep 2D DEM-based overland flow routing simulation
    over a 0–3 hour forecast horizon.
    """
    try:
        engine = NowcastSimulationEngine(gis_provider=get_gis_provider())
        result = engine.run_nowcast(
            rainfall_forecast=payload.rainfall_forecast,
            default_rainfall_mm_hr=payload.rainfall_mm_hr or 45.0,
            forecast_minutes=payload.forecast_minutes,
            timestep_minutes=payload.timestep_minutes,
            curve_number=payload.curve_number,
        )
        return result
    except (ValueError, Exception) as exc:
        return JSONResponse(
            status_code=400,
            content={"error": str(exc)},
        )

