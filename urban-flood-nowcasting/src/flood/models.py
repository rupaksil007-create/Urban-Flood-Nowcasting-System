from pydantic import BaseModel, Field
import numpy as np
from typing import Optional

class SurfaceModelParams(BaseModel):
    """
    Pydantic schema validating non-array parameters for the surface accumulation model.
    """
    cell_area_m2: float = Field(
        ...,
        gt=0.0,
        description="Area of each grid cell in square meters (must be positive)"
    )
    timestep_seconds: float = Field(
        ...,
        gt=0.0,
        description="Simulation timestep in seconds (must be positive)"
    )

def validate_grid_array(arr: np.ndarray, name: str, allow_negative: bool = False) -> None:
    """
    Validates that a grid array is a 2D NumPy array with non-negative values (unless allowed).
    
    Args:
        arr (np.ndarray): The array to validate.
        name (str): Name of the array for error reporting.
        allow_negative (bool): Whether to permit negative values (e.g. for DEM).
        
    Raises:
        TypeError: If the input is not a NumPy ndarray.
        ValueError: If the array is not 2D or contains negative values.
    """
    if not isinstance(arr, np.ndarray):
        raise TypeError(f"{name} must be a numpy ndarray")
    if arr.ndim != 2:
        raise ValueError(f"{name} must be a 2D grid (got {arr.ndim}D)")
    if not allow_negative and np.any(arr < 0.0):
        raise ValueError(f"{name} cannot contain negative values")

def validate_surface_model_inputs(
    runoff_depth_mm: np.ndarray,
    cell_area_m2: float,
    timestep_seconds: float,
    initial_water_depth_m: Optional[np.ndarray] = None,
    dem_elevation_m: Optional[np.ndarray] = None,
) -> None:
    """
    Performs comprehensive validation for all inputs to the surface accumulation model.
    
    Args:
        runoff_depth_mm (np.ndarray): 2D grid of runoff depth in millimetres.
        cell_area_m2 (float): Area of each grid cell in square metres.
        timestep_seconds (float): Length of the time step in seconds.
        initial_water_depth_m (np.ndarray, optional): 2D grid of initial surface water depth in metres.
        dem_elevation_m (np.ndarray, optional): 2D grid of ground surface elevation in metres.
        
    Raises:
        ValidationError/TypeError/ValueError: If any input fails validation.
    """
    # 1. Validate scalars using Pydantic
    SurfaceModelParams(cell_area_m2=cell_area_m2, timestep_seconds=timestep_seconds)
    
    # 2. Validate runoff_depth_mm array
    validate_grid_array(runoff_depth_mm, "runoff_depth_mm")
    
    # 3. Validate initial_water_depth_m array if provided
    if initial_water_depth_m is not None:
        validate_grid_array(initial_water_depth_m, "initial_water_depth_m")
        
        # Check that initial grid dimensions match runoff grid
        if initial_water_depth_m.shape != runoff_depth_mm.shape:
            raise ValueError(
                f"initial_water_depth_m shape {initial_water_depth_m.shape} "
                f"must match runoff_depth_mm shape {runoff_depth_mm.shape}"
            )
            
    # 4. Validate dem_elevation_m array if provided
    if dem_elevation_m is not None:
        validate_grid_array(dem_elevation_m, "dem_elevation_m", allow_negative=True)
        
        # Check that DEM grid dimensions match runoff grid
        if dem_elevation_m.shape != runoff_depth_mm.shape:
            raise ValueError(
                f"dem_elevation_m shape {dem_elevation_m.shape} "
                f"must match runoff_depth_mm shape {runoff_depth_mm.shape}"
            )
