from datetime import datetime
from pydantic import BaseModel, Field

class RainfallRecord(BaseModel):
    """
    Pydantic model representing a single rainfall measurement.
    """
    timestamp: datetime = Field(..., description="Timestamp of the rainfall measurement (UTC or local with offset)")
    latitude: float = Field(..., ge=-90.0, le=90.0, description="Latitude of the measurement point (-90 to 90)")
    longitude: float = Field(..., ge=-180.0, le=180.0, description="Longitude of the measurement point (-180 to 180)")
    rainfall_mm_hr: float = Field(..., ge=0.0, description="Rainfall intensity in mm/hr (must be non-negative)")

class RainfallDataset(BaseModel):
    """
    Pydantic model representing a collection of validated rainfall records.
    """
    records: list[RainfallRecord]
