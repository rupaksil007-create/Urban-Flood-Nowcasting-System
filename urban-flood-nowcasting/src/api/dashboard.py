from fastapi import APIRouter
from datetime import datetime, timezone

router = APIRouter()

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
def get_current_flood(rainfall_mm_hr: float = 45.0, forecast_minutes: int = 60):
    """
    Returns synthetic flood forecast data based on current rainfall intensity.
    """
    # Basic logic to vary synthetic parameters depending on rainfall_mm_hr
    if rainfall_mm_hr <= 0.0:
        max_depth_cm = 0
        high_risk_locations = 0
    elif rainfall_mm_hr <= 10.0:
        max_depth_cm = 3
        high_risk_locations = 1
    elif rainfall_mm_hr <= 30.0:
        max_depth_cm = 12
        high_risk_locations = 3
    elif rainfall_mm_hr <= 50.0:
        max_depth_cm = 24
        high_risk_locations = 6
    else:
        max_depth_cm = 48
        high_risk_locations = 11

    return {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "rainfall_mm_hr": rainfall_mm_hr,
        "forecast_minutes": forecast_minutes,
        "max_depth_cm": max_depth_cm,
        "high_risk_locations": high_risk_locations,
        "data_status": "SYNTHETIC DEMO DATA"
    }
