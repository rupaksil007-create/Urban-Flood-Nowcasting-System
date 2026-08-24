from pydantic import BaseModel, Field

class RunoffInput(BaseModel):
    """
    Pydantic schema validating input parameters for runoff calculation.
    """
    rainfall_mm: float = Field(
        ..., 
        ge=0.0, 
        description="Rainfall depth in millimeters (must be non-negative)"
    )
    curve_number: float = Field(
        ..., 
        gt=0.0, 
        le=100.0, 
        description="SCS Curve Number (must be between 0 exclusive and 100 inclusive)"
    )

class RunoffOutput(BaseModel):
    """
    Pydantic schema representing the verified output metrics of the SCS-CN calculation.
    """
    rainfall_mm: float = Field(..., description="Original input rainfall depth in mm")
    curve_number: float = Field(..., description="SCS Curve Number used")
    retention_mm: float = Field(..., description="Potential maximum retention S in mm")
    runoff_mm: float = Field(..., description="Calculated direct runoff depth Q in mm")
    runoff_fraction: float = Field(
        ..., 
        ge=0.0, 
        le=1.0, 
        description="Ratio of direct runoff to total rainfall (Q / P)"
    )
