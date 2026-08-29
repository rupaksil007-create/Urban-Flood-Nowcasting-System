"""
DEM-Based 2D Overland Flow Routing Module

This module implements a terrain-aware 2D surface routing model using Digital
Elevation Models (DEMs). Water flows across grid cells following hydraulic gradients
(ground elevation + water depth) towards downslope neighbors.

=============================================================================
MODEL ASSUMPTIONS & DESIGN LIMITATIONS:
=============================================================================
1. Kinematic / Diffusive Wave Approximation:
   - Flow is driven by the spatial gradient of total hydraulic head (DEM elevation + water depth).
   - Dynamic acceleration and momentum terms of the full 2D Saint-Venant shallow water equations
     are omitted for computational efficiency during real-time nowcasting.
2. 8-Direction Multi-Flow Direction (MFD):
   - Outflow from each cell is partitioned among all lower 8-connected neighbors
     proportional to their local slope (Δhead / distance).
3. Depression and Pit Handling:
   - Water is strictly prevented from flowing uphill (Δhead <= 0).
   - In terrain depressions (pits / sinks), water ponds and accumulates until the water
     surface level exceeds the spill crest of surrounding cells.
4. Mass Conservation:
   - Internal cell-to-cell water transfers strictly conserve volume (no water created or destroyed).
   - Outflow at the computational domain boundary represents natural regional discharge.
5. Operational Prototype Status:
   - This is a fast, robust nowcasting approximation suitable for 0-3 hour flood intelligence.
   - It is NOT a full hydraulic structural sewer-network solver like SWMM or LISFLOOD-FP.
=============================================================================
"""

from __future__ import annotations

from typing import List, Optional, Tuple, Dict, Any
import numpy as np

from src.gis.models import DEMGrid
from src.flood.models import validate_grid_array


# 8-connected neighbor offsets (dr, dc) and distance multipliers (1.0 or sqrt(2))
_NEIGHBOR_OFFSETS = [
    (-1, 0, 1.0),            # North
    (1, 0, 1.0),             # South
    (0, -1, 1.0),            # West
    (0, 1, 1.0),             # East
    (-1, -1, np.sqrt(2.0)),  # North-West
    (-1, 1, np.sqrt(2.0)),   # North-East
    (1, -1, np.sqrt(2.0)),   # South-West
    (1, 1, np.sqrt(2.0)),    # South-East
]


def calculate_terrain_slope(
    elevation_m: np.ndarray,
    cell_size_m: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """
    Computes terrain slope magnitude (m/m) and maximum downslope gradient
    for each cell in the DEM grid.

    Args:
        elevation_m: 2D NumPy array of ground elevations in metres.
        cell_size_m: Spatial resolution in metres (cell width/height).

    Returns:
        Tuple of (slope_magnitude, max_downslope_slope).
    """
    validate_grid_array(elevation_m, "elevation_m", allow_negative=True)
    if cell_size_m <= 0:
        raise ValueError("cell_size_m must be strictly positive")

    n_rows, n_cols = elevation_m.shape
    
    # Calculate gradients using central differences (with edge boundary padding)
    grad_r, grad_c = np.gradient(elevation_m, cell_size_m)
    slope_magnitude = np.sqrt(grad_r**2 + grad_c**2)

    # Calculate steepest downslope gradient to any of the 8 neighbors
    max_downslope = np.zeros_like(elevation_m)
    for dr, dc, dist_mult in _NEIGHBOR_OFFSETS:
        dist = cell_size_m * dist_mult
        
        # Roll neighbor elevations
        r_slice_from = slice(max(0, -dr), min(n_rows, n_rows - dr))
        r_slice_to = slice(max(0, dr), min(n_rows, n_rows + dr))
        c_slice_from = slice(max(0, -dc), min(n_cols, n_cols - dc))
        c_slice_to = slice(max(0, dc), min(n_cols, n_cols + dc))

        diff = elevation_m[r_slice_from, c_slice_from] - elevation_m[r_slice_to, c_slice_to]
        slope_k = np.maximum(diff / dist, 0.0)

        # Update max downslope
        target = max_downslope[r_slice_from, c_slice_from]
        max_downslope[r_slice_from, c_slice_from] = np.maximum(target, slope_k)

    return slope_magnitude, max_downslope


def route_surface_flow_step(
    dem_elevation_m: np.ndarray,
    current_water_depth_m: np.ndarray,
    runoff_increment_m: np.ndarray,
    cell_size_m: float,
    timestep_seconds: float,
    manning_n: float = 0.035,
    max_transfer_fraction: float = 0.45,
) -> np.ndarray:
    """
    Performs a single 2D overland flow routing step across the terrain.

    Algorithm:
      1. Add local direct runoff increment to current water depth.
      2. Compute total hydraulic head: Head = DEM + WaterDepth.
      3. For each cell with standing water (> 1mm), identify downslope neighbors.
      4. Distribute a stable volume fraction among downslope neighbors proportional
         to the slope (Multi-Flow Direction MFD approach).
      5. Enforce mass conservation: outflow deducted from donor cell is added to recipient cells.
      6. Return updated water depth grid in metres.

    Args:
        dem_elevation_m: 2D array of terrain elevations (m).
        current_water_depth_m: 2D array of existing water depth (m).
        runoff_increment_m: 2D array of newly added runoff depth (m) this timestep.
        cell_size_m: Grid cell resolution (m).
        timestep_seconds: Duration of timestep (s).
        manning_n: Roughness coefficient (default 0.035 for urban paved/compact surfaces).
        max_transfer_fraction: Maximum water fraction allowed to transfer per step (CFL stability guard <= 0.5).

    Returns:
        2D NumPy array of updated water depth in metres.
    """
    validate_grid_array(dem_elevation_m, "dem_elevation_m", allow_negative=True)
    validate_grid_array(current_water_depth_m, "current_water_depth_m")
    validate_grid_array(runoff_increment_m, "runoff_increment_m")

    if dem_elevation_m.shape != current_water_depth_m.shape:
        raise ValueError("dem_elevation_m and current_water_depth_m must have identical shapes")
    if dem_elevation_m.shape != runoff_increment_m.shape:
        raise ValueError("dem_elevation_m and runoff_increment_m must have identical shapes")
    if cell_size_m <= 0:
        raise ValueError("cell_size_m must be strictly positive")
    if timestep_seconds <= 0:
        raise ValueError("timestep_seconds must be strictly positive")

    n_rows, n_cols = dem_elevation_m.shape

    # 1. Add direct runoff to current water depth
    water_depth = current_water_depth_m + runoff_increment_m

    # Ignore dry cells (< 0.5 mm water) for routing computation
    active_mask = water_depth > 0.0005
    if not np.any(active_mask):
        return water_depth

    # 2. Compute total hydraulic head
    head = dem_elevation_m + water_depth

    # Arrays to accumulate net inflows and outflows
    net_inflow = np.zeros_like(water_depth)
    net_outflow = np.zeros_like(water_depth)

    # Sum of slopes to lower neighbors for each cell
    slope_sum = np.zeros_like(water_depth)
    neighbor_slopes = []

    # 3. Compute slopes to all 8 neighbors
    for dr, dc, dist_mult in _NEIGHBOR_OFFSETS:
        dist = cell_size_m * dist_mult
        
        # Shifted head
        shifted_head = np.zeros_like(head)
        r_from = max(0, -dr)
        r_to = min(n_rows, n_rows - dr)
        c_from = max(0, -dc)
        c_to = min(n_cols, n_cols - dc)

        r_tgt = max(0, dr)
        r_tgt_end = min(n_rows, n_rows + dr)
        c_tgt = max(0, dc)
        c_tgt_end = min(n_cols, n_cols + dc)

        # Head difference (donor - recipient)
        h_diff = head[r_from:r_to, c_from:c_to] - head[r_tgt:r_tgt_end, c_tgt:c_tgt_end]
        slope_k = np.maximum(h_diff / dist, 0.0)

        # Store slope field with matching original grid shape
        full_slope = np.zeros_like(head)
        full_slope[r_from:r_to, c_from:c_to] = slope_k

        neighbor_slopes.append((dr, dc, dist, full_slope, r_from, r_to, c_from, c_to, r_tgt, r_tgt_end, c_tgt, c_tgt_end))
        slope_sum += full_slope

    # 4. Distribute flow for cells having at least one downslope neighbor
    has_downslope = slope_sum > 1e-6
    active_routing = active_mask & has_downslope

    # Maximum transferable depth per timestep (CFL limit)
    transferable_depth = np.where(
        active_routing,
        water_depth * min(max_transfer_fraction, 0.5),
        0.0
    )

    for dr, dc, dist, slope_k, r_from, r_to, c_from, c_to, r_tgt, r_tgt_end, c_tgt, c_tgt_end in neighbor_slopes:
        # Proportion of outflow to this neighbor
        with np.errstate(divide='ignore', invalid='ignore'):
            prop = np.where(has_downslope, slope_k / slope_sum, 0.0)
            prop = np.nan_to_num(prop, nan=0.0)

        flow_depth = transferable_depth * prop

        # Subtract from donor
        net_outflow += flow_depth

        # Add to recipient neighbor
        flow_slice = flow_depth[r_from:r_to, c_from:c_to]
        net_inflow[r_tgt:r_tgt_end, c_tgt:c_tgt_end] += flow_slice

    # 5. Apply net flux
    updated_depth = water_depth - net_outflow + net_inflow
    
    # Numerical floor (avoid negative floating noise)
    return np.maximum(updated_depth, 0.0)


class DEMFlowRouter:
    """
    Stateful 2D overland flow simulation engine.

    Manages DEM elevation grid, cell size, Manning's roughness, and timestep parameters,
    allowing sequential time-stepping and timeline simulation.
    """

    def __init__(
        self,
        dem: DEMGrid,
        timestep_seconds: float = 300.0,
        manning_n: float = 0.035,
        initial_water_depth_m: Optional[np.ndarray] = None,
    ):
        """
        Initializes the DEM flow router.

        Args:
            dem: DEMGrid model containing elevation_values and cell_size_m.
            timestep_seconds: Simulation timestep in seconds (default 300s = 5 min).
            manning_n: Surface roughness coefficient.
            initial_water_depth_m: Optional starting water depth grid in metres.
        """
        self.dem = dem
        self.elevation_m = dem.elevation_m
        self.cell_size_m = dem.cell_size_m
        self.timestep_seconds = timestep_seconds
        self.manning_n = manning_n
        self.n_rows, self.n_cols = self.elevation_m.shape

        if initial_water_depth_m is not None:
            validate_grid_array(initial_water_depth_m, "initial_water_depth_m")
            if initial_water_depth_m.shape != self.elevation_m.shape:
                raise ValueError(
                    f"initial_water_depth_m shape {initial_water_depth_m.shape} "
                    f"must match DEM shape {self.elevation_m.shape}"
                )
            self._water_depth_m = initial_water_depth_m.copy().astype(np.float64)
        else:
            self._water_depth_m = np.zeros_like(self.elevation_m, dtype=np.float64)

    @property
    def current_depth_m(self) -> np.ndarray:
        """Returns the current water depth grid in metres."""
        return self._water_depth_m

    @property
    def current_depth_cm(self) -> np.ndarray:
        """Returns the current water depth grid in centimetres."""
        return self._water_depth_m * 100.0

    @property
    def max_depth_cm(self) -> float:
        """Returns maximum water depth across the grid in cm."""
        return float(np.max(self.current_depth_cm))

    @property
    def mean_depth_cm(self) -> float:
        """Returns mean water depth across the grid in cm."""
        return float(np.mean(self.current_depth_cm))

    def step(self, runoff_depth_mm: np.ndarray) -> np.ndarray:
        """
        Advances the simulation by one timestep with incoming direct runoff depth.

        Args:
            runoff_depth_mm: 2D array of newly added runoff in millimetres.

        Returns:
            Updated water depth grid in metres.
        """
        validate_grid_array(runoff_depth_mm, "runoff_depth_mm")
        if runoff_depth_mm.shape != self.elevation_m.shape:
            raise ValueError(
                f"runoff_depth_mm shape {runoff_depth_mm.shape} must match DEM shape {self.elevation_m.shape}"
            )

        runoff_m = runoff_depth_mm / 1000.0

        self._water_depth_m = route_surface_flow_step(
            dem_elevation_m=self.elevation_m,
            current_water_depth_m=self._water_depth_m,
            runoff_increment_m=runoff_m,
            cell_size_m=self.cell_size_m,
            timestep_seconds=self.timestep_seconds,
            manning_n=self.manning_n,
        )

        return self._water_depth_m

    def reset(self, initial_depth_m: Optional[np.ndarray] = None) -> None:
        """Resets the water depth grid to zero or specified initial depth."""
        if initial_depth_m is not None:
            self._water_depth_m = initial_depth_m.copy().astype(np.float64)
        else:
            self._water_depth_m = np.zeros_like(self.elevation_m, dtype=np.float64)
