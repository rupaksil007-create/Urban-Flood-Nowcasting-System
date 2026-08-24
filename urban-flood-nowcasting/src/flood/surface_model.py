"""
Surface Water Accumulation Model

This module implements a simplified surface-water storage and accumulation model.
It calculates local surface water depths based on direct runoff input depths.

WARNING / DESIGN LIMITATIONS:
1. This is a simplified surface storage/accumulation model, NOT a full 2D shallow-water
   hydraulic solver (such as LISFLOOD-FP or similar diffusion/dynamic wave models).
2. It does NOT utilize a Digital Elevation Model (DEM) for topographical routing.
3. It does NOT implement flow routing between cells; water is accumulated locally
   and does not flow to adjacent cells.
4. It does NOT account for drainage networks (e.g. storm sewers, drainage inlets)
   or post-runoff soil infiltration losses.
5. It does NOT use machine learning.
"""

import numpy as np
from typing import Optional
from src.flood.models import validate_surface_model_inputs

def accumulate_surface_water(
    runoff_depth_mm: np.ndarray,
    cell_area_m2: float,
    timestep_seconds: float,
    initial_water_depth_m: Optional[np.ndarray] = None
) -> np.ndarray:
    """
    Accumulates runoff depth into a 2D grid of surface water depth for a single time step.
    
    Runoff depth is converted from millimetres to metres and added directly to the local
    surface water depth grid.
    
    Args:
        runoff_depth_mm (np.ndarray): 2D NumPy array of direct runoff depth in millimetres.
        cell_area_m2 (float): Area of each grid cell in square metres (must be positive).
        timestep_seconds (float): Length of the time step in seconds (must be positive).
        initial_water_depth_m (np.ndarray, optional): 2D NumPy array of initial surface water depth in metres.
            If None, defaults to a zero grid of the same dimensions as runoff_depth_mm.
            
    Returns:
        np.ndarray: 2D NumPy array of updated surface water depth in metres.
    """
    # 1. Validate inputs
    validate_surface_model_inputs(
        runoff_depth_mm=runoff_depth_mm,
        cell_area_m2=cell_area_m2,
        timestep_seconds=timestep_seconds,
        initial_water_depth_m=initial_water_depth_m
    )
    
    # 2. Set up initial water depth array (avoid modifying the input in place)
    if initial_water_depth_m is None:
        water_depth_m = np.zeros_like(runoff_depth_mm, dtype=np.float64)
    else:
        water_depth_m = initial_water_depth_m.copy().astype(np.float64)
        
    # 3. Convert runoff depth from millimetres to metres
    runoff_depth_m = runoff_depth_mm / 1000.0
    
    # 4. Add the runoff water to the surface-water depth grid
    water_depth_m += runoff_depth_m
    
    return water_depth_m

def convert_meters_to_centimeters(depth_m: np.ndarray) -> np.ndarray:
    """
    Converts a water depth grid from metres to centimetres for display.
    
    Args:
        depth_m (np.ndarray): NumPy array of water depth in metres.
        
    Returns:
        np.ndarray: NumPy array of water depth in centimetres.
    """
    if not isinstance(depth_m, np.ndarray):
        raise TypeError("depth_m must be a numpy ndarray")
    return depth_m * 100.0

class SurfaceAccumulationModel:
    """
    Stateful model class for simulating surface water accumulation over multiple time steps.
    
    This manages state (the water depth grid) and configuration (cell area, timestep)
    and allows advancing the model using the step() method.
    """
    def __init__(
        self,
        cell_area_m2: float,
        timestep_seconds: float,
        initial_water_depth_m: Optional[np.ndarray] = None
    ):
        """
        Initializes the stateful surface water accumulation model.
        
        Args:
            cell_area_m2 (float): Area of each grid cell in square metres (must be positive).
            timestep_seconds (float): Length of the time step in seconds (must be positive).
            initial_water_depth_m (np.ndarray, optional): 2D NumPy array of initial surface water depth in metres.
        """
        # Use a dummy array for configuration validation of scalar values
        if initial_water_depth_m is not None:
            dummy_runoff = np.zeros_like(initial_water_depth_m)
        else:
            dummy_runoff = np.zeros((1, 1), dtype=np.float64)
            
        validate_surface_model_inputs(
            runoff_depth_mm=dummy_runoff,
            cell_area_m2=cell_area_m2,
            timestep_seconds=timestep_seconds,
            initial_water_depth_m=initial_water_depth_m
        )
        
        self.cell_area_m2 = cell_area_m2
        self.timestep_seconds = timestep_seconds
        
        if initial_water_depth_m is not None:
            self._current_depth_m = initial_water_depth_m.copy().astype(np.float64)
        else:
            self._current_depth_m = None
            
    def step(self, runoff_depth_mm: np.ndarray) -> np.ndarray:
        """
        Advances the model by one time step, accumulating the runoff depth.
        
        Args:
            runoff_depth_mm (np.ndarray): 2D NumPy array of direct runoff depth in millimetres.
            
        Returns:
            np.ndarray: 2D NumPy array of updated surface water depth in metres.
        """
        self._current_depth_m = accumulate_surface_water(
            runoff_depth_mm=runoff_depth_mm,
            cell_area_m2=self.cell_area_m2,
            timestep_seconds=self.timestep_seconds,
            initial_water_depth_m=self._current_depth_m
        )
        return self._current_depth_m

    @property
    def current_depth_m(self) -> Optional[np.ndarray]:
        """Returns the current surface water depth in metres (or None if not yet updated or initialized)."""
        return self._current_depth_m

    @property
    def current_depth_cm(self) -> Optional[np.ndarray]:
        """Returns the current surface water depth in centimetres."""
        if self._current_depth_m is None:
            return None
        return convert_meters_to_centimeters(self._current_depth_m)
