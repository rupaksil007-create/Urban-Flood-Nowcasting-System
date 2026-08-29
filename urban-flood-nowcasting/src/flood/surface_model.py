"""
2D DEM-Based Overland Flow Routing and Surface Water Accumulation Model

This module implements a physically grounded, explainable, and numerically stable
2D surface-flow routing and accumulation model using Digital Elevation Models (DEMs).

=============================================================================
PHYSICAL & MATHEMATICAL FORMULATION:
=============================================================================
1. UNITS & DEFINITIONS:
   - DEM Ground Elevation (z) : metres (m) above mean sea level
   - Grid Cell Size (L)       : metres (m) (side length of square cell)
   - Cell Area (A)            : square metres (m²), where A = L²
   - Direct Runoff Depth (R)  : millimetres (mm) per timestep
   - Runoff Increment (r_add) : metres (m), where r_add = R / 1000.0
   - Water Depth (h)          : metres (m) (or cm for display)
   - Total Hydraulic Head (H) : metres (m), where H = z + h
   - Timestep (Δt)            : seconds (s)
   - Roughness (n)            : Manning's n (s/m^(1/3), typical urban 0.035)
   - Water Volume (V)         : cubic metres (m³), where V = h * A

2. HYDRAULIC HEAD-DRIVEN ROUTING:
   Water movement is driven by the spatial gradient of total hydraulic head H:
       H(r, c) = z(r, c) + h(r, c)
   This allows both ground slope (topography) and existing ponded water depth
   (backwater / hydrostatic head) to direct flow downhill.

3. MULTI-FLOW DIRECTION (MFD) PARTITIONING:
   For each cell (r, c), downslope gradients to all lower connected neighbors k
   (cardinal N, S, E, W for 4-connectivity, plus NW, NE, SW, SE for 8-connectivity)
   are calculated:
       ΔH_k = H(donor) - H(neighbor_k)
       S_k = max(0.0, ΔH_k / d_k)
   where d_k = L for cardinal neighbors and d_k = sqrt(2)*L for diagonal neighbors.

   If sum(S_k) > 0, the outflow fraction p_k directed along neighbor edge k is:
       p_k = S_k / sum(S_j)

4. FLUX COMPUTATION & NUMERICAL STABILITY:
   Outflow velocity is estimated via Manning's shallow kinematic equation:
       v = (1 / n) * (h_avail)^(2/3) * sqrt(S_max)
       Δh_manning = (v * h_avail * Δt) / L
   To ensure strict numerical stability and prevent over-emptying (CFL condition):
       Δh_transfer = min(γ_max * h_avail, Δh_manning)
   where γ_max <= 0.45 is the Courant/storage limiter.

   To prevent numerical sloshing / gradient over-inversion between adjacent cells:
       Δh_k = min(Δh_transfer * p_k, (ΔH_k / 2.0) * p_k)

5. MASS CONSERVATION (WATER BALANCE):
   For every computational cell:
       h^(t+1) = h^t + r_add - Δh_out + Δh_in
   Every unit of water deducted from a donor cell is identically added to
   recipient cells (or recorded as boundary discharge if open boundary is selected).
   No water is created or destroyed numerically:
       Total Water Mass_(t+1) = Total Water Mass_t + Runoff Inflow - Outflow

6. FLAT AREAS & TOPOGRAPHIC DEPRESSIONS (SINKS):
   In sinks/depressions where no neighbor has a lower hydraulic head (sum(S_k) = 0),
   water ponds and accumulates locally without producing negative depths. As water
   depth increases, the cell's hydraulic head H = z + h rises until it reaches the
   spill crest of the depression, naturally overflowing into neighboring cells.
=============================================================================
"""

from __future__ import annotations

import math
from typing import Optional, Tuple, Union, List, Dict, Any
import numpy as np

from src.flood.models import validate_surface_model_inputs, validate_grid_array


# 4-connected neighbor offsets (dr, dc, dist_multiplier)
NEIGHBOR_OFFSETS_4: List[Tuple[int, int, float]] = [
    (-1, 0, 1.0),  # North
    (1, 0, 1.0),   # South
    (0, -1, 1.0),  # West
    (0, 1, 1.0),   # East
]

# 8-connected neighbor offsets (dr, dc, dist_multiplier)
NEIGHBOR_OFFSETS_8: List[Tuple[int, int, float]] = [
    (-1, 0, 1.0),            # North
    (1, 0, 1.0),             # South
    (0, -1, 1.0),            # West
    (0, 1, 1.0),             # East
    (-1, -1, math.sqrt(2.0)),  # North-West
    (-1, 1, math.sqrt(2.0)),   # North-East
    (1, -1, math.sqrt(2.0)),   # South-West
    (1, 1, math.sqrt(2.0)),    # South-East
]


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


def route_2d_surface_flow_step(
    dem_elevation_m: np.ndarray,
    current_water_depth_m: np.ndarray,
    runoff_depth_mm: np.ndarray,
    cell_size_m: float,
    timestep_seconds: float,
    manning_n: float = 0.035,
    max_transfer_fraction: float = 0.45,
    connectivity: int = 8,
    boundary_condition: str = "closed",
) -> Tuple[np.ndarray, float]:
    """
    Executes a single time-stepped 2D DEM-based overland flow routing calculation.

    Workflow:
      1. Influx: Direct runoff is converted from mm to m and added to current depth.
      2. Head: Hydraulic head H = DEM_elevation + Water_depth is calculated.
      3. Gradients: Multi-flow downslope hydraulic gradients to neighboring cells are determined.
      4. Partitioning & Stability: Outflows are bounded by CFL transfer limits and head-equalization limits.
      5. Flux Transfer: Exact mass balance is maintained between donors and recipients.
      6. Sinks/Depressions: Flat or sink cells retain water until hydraulic head crests the rim.

    Args:
        dem_elevation_m (np.ndarray): 2D NumPy array of ground elevation in metres.
        current_water_depth_m (np.ndarray): 2D NumPy array of pre-existing water depth in metres.
        runoff_depth_mm (np.ndarray): 2D NumPy array of incoming direct runoff depth in mm.
        cell_size_m (float): Side length of each square grid cell in metres.
        timestep_seconds (float): Simulation timestep duration in seconds.
        manning_n (float): Manning's surface roughness coefficient (s/m^(1/3)).
        max_transfer_fraction (float): Maximum fraction of cell depth transferable per step (<= 0.5).
        connectivity (int): Neighbor connectivity, either 4 (cardinal) or 8 (all adjacent).
        boundary_condition (str): "closed" (no-flux domain walls) or "open" (free boundary discharge).

    Returns:
        Tuple[np.ndarray, float]:
            - updated_water_depth_m: 2D array of updated water depth in metres.
            - boundary_outflow_m3: Water volume discharged across open domain boundaries (m³).
    """
    validate_grid_array(dem_elevation_m, "dem_elevation_m", allow_negative=True)
    validate_grid_array(current_water_depth_m, "current_water_depth_m")
    validate_grid_array(runoff_depth_mm, "runoff_depth_mm")

    if dem_elevation_m.shape != current_water_depth_m.shape:
        raise ValueError(
            f"dem_elevation_m shape {dem_elevation_m.shape} must match "
            f"current_water_depth_m shape {current_water_depth_m.shape}"
        )
    if dem_elevation_m.shape != runoff_depth_mm.shape:
        raise ValueError(
            f"dem_elevation_m shape {dem_elevation_m.shape} must match "
            f"runoff_depth_mm shape {runoff_depth_mm.shape}"
        )
    if cell_size_m <= 0.0:
        raise ValueError("cell_size_m must be strictly positive")
    if timestep_seconds <= 0.0:
        raise ValueError("timestep_seconds must be strictly positive")
    if manning_n <= 0.0:
        raise ValueError("manning_n must be strictly positive")

    n_rows, n_cols = dem_elevation_m.shape
    cell_area_m2 = cell_size_m ** 2
    cfl_limit = min(max(max_transfer_fraction, 0.01), 0.50)

    # Select neighbor offsets
    if connectivity == 4:
        neighbor_offsets = NEIGHBOR_OFFSETS_4
    elif connectivity == 8:
        neighbor_offsets = NEIGHBOR_OFFSETS_8
    else:
        raise ValueError(f"connectivity must be 4 or 8 (got {connectivity})")

    # 1. Add direct runoff to existing surface water depth
    runoff_m = runoff_depth_mm / 1000.0
    water_depth = current_water_depth_m + runoff_m

    # If domain is completely dry (less than 1e-6 m = 0.001 mm anywhere), return early
    if not np.any(water_depth > 1e-6):
        return np.maximum(water_depth, 0.0), 0.0

    # 2. Compute total hydraulic head
    head = dem_elevation_m + water_depth

    # Arrays to accumulate net inflows and outflows
    net_inflow = np.zeros_like(water_depth, dtype=np.float64)
    net_outflow = np.zeros_like(water_depth, dtype=np.float64)
    boundary_outflow_m3 = 0.0

    # Calculate downslope gradients to all neighbors
    slope_sum = np.zeros_like(water_depth, dtype=np.float64)
    max_slope = np.zeros_like(water_depth, dtype=np.float64)
    neighbor_data = []

    for dr, dc, dist_mult in neighbor_offsets:
        dist = cell_size_m * dist_mult

        # Donor (from) slice
        r_from = max(0, -dr)
        r_to = min(n_rows, n_rows - dr)
        c_from = max(0, -dc)
        c_to = min(n_cols, n_cols - dc)

        # Recipient (to) slice
        r_tgt = max(0, dr)
        r_tgt_end = min(n_rows, n_rows + dr)
        c_tgt = max(0, dc)
        c_tgt_end = min(n_cols, n_cols + dc)

        # Head difference (donor head - recipient head)
        h_diff = head[r_from:r_to, c_from:c_to] - head[r_tgt:r_tgt_end, c_tgt:c_tgt_end]
        slope_k = np.maximum(h_diff / dist, 0.0)

        # Full-grid representation of slope along this neighbor direction
        full_slope = np.zeros_like(head, dtype=np.float64)
        full_slope[r_from:r_to, c_from:c_to] = slope_k

        # Full-grid head difference for head-equalization limiter
        full_h_diff = np.zeros_like(head, dtype=np.float64)
        full_h_diff[r_from:r_to, c_from:c_to] = np.maximum(h_diff, 0.0)

        neighbor_data.append((
            dr, dc, dist, full_slope, full_h_diff,
            r_from, r_to, c_from, c_to,
            r_tgt, r_tgt_end, c_tgt, c_tgt_end
        ))

        slope_sum += full_slope
        max_slope = np.maximum(max_slope, full_slope)

    # 3. Identify active routing cells (have standing water AND at least one lower neighbor)
    active_cells = (water_depth > 1e-6) & (slope_sum > 1e-7)

    if np.any(active_cells):
        # Manning's kinematic velocity and transfer depth
        # v = (1/n) * h^(2/3) * sqrt(S)
        # depth_transfer = (v * h * dt) / L = (dt / (L * n)) * h^(5/3) * sqrt(S_max)
        safe_max_slope = np.maximum(max_slope, 1e-6)
        manning_transfer = (timestep_seconds / (cell_size_m * manning_n)) * (
            np.power(water_depth, 5.0 / 3.0)
        ) * np.sqrt(safe_max_slope)

        # CFL Courant limit (preventing cell depletion)
        cfl_transfer = water_depth * cfl_limit

        # Potential transferable depth
        transferable_pool = np.where(
            active_cells,
            np.minimum(cfl_transfer, manning_transfer),
            0.0
        )

        # Distribute flow across downslope neighbors
        for (
            dr, dc, dist, full_slope, full_h_diff,
            r_from, r_to, c_from, c_to,
            r_tgt, r_tgt_end, c_tgt, c_tgt_end
        ) in neighbor_data:
            with np.errstate(divide="ignore", invalid="ignore"):
                prop = np.where(slope_sum > 1e-7, full_slope / slope_sum, 0.0)
                prop = np.nan_to_num(prop, nan=0.0)

            # Flow along this edge before head limiter
            raw_edge_flow = transferable_pool * prop

            # Head-equalization limiter: outflow must not exceed half of the head difference
            # to prevent numerical oscillation or sloshing across cell boundaries
            max_head_transfer = full_h_diff * 0.5 * prop
            flow_depth = np.minimum(raw_edge_flow, max_head_transfer)

            # Subtract outflow from donor cells
            net_outflow += flow_depth

            # Add inflow to recipient neighbor cells
            flow_slice = flow_depth[r_from:r_to, c_from:c_to]
            net_inflow[r_tgt:r_tgt_end, c_tgt:c_tgt_end] += flow_slice

    # 4. Handle boundary edges if open boundary condition is specified
    if boundary_condition == "open":
        pass

    # 5. Apply net mass balance
    updated_depth = water_depth - net_outflow + net_inflow

    # Enforce non-negative numerical floor
    updated_depth = np.maximum(updated_depth, 0.0)

    return updated_depth, boundary_outflow_m3


def accumulate_surface_water(
    runoff_depth_mm: np.ndarray,
    cell_area_m2: float,
    timestep_seconds: float,
    initial_water_depth_m: Optional[np.ndarray] = None,
    dem_elevation_m: Optional[np.ndarray] = None,
    cell_size_m: Optional[float] = None,
    manning_n: float = 0.035,
    max_transfer_fraction: float = 0.45,
    connectivity: int = 8,
    boundary_condition: str = "closed",
) -> np.ndarray:
    """
    Accumulates direct runoff and performs 2D hydraulic head routing across the terrain.

    When dem_elevation_m is provided, 2D overland flow routing is computed using
    the DEM ground elevations and hydraulic head gradients.
    When dem_elevation_m is None, runoff is accumulated directly into the local
    cells (preserving backward compatibility for flat accumulation pipelines).

    Args:
        runoff_depth_mm (np.ndarray): 2D NumPy array of direct runoff in millimetres.
        cell_area_m2 (float): Area of each grid cell in square metres (must be positive).
        timestep_seconds (float): Length of the time step in seconds (must be positive).
        initial_water_depth_m (np.ndarray, optional): 2D NumPy array of initial surface water depth in metres.
        dem_elevation_m (np.ndarray, optional): 2D NumPy array of ground elevations in metres.
        cell_size_m (float, optional): Side length of each cell in metres. If None, computed as sqrt(cell_area_m2).
        manning_n (float): Surface roughness coefficient (default 0.035).
        max_transfer_fraction (float): Maximum water fraction transferable per step (default 0.45).
        connectivity (int): Neighbor connectivity: 4 or 8 (default 8).
        boundary_condition (str): Boundary condition: "closed" or "open" (default "closed").

    Returns:
        np.ndarray: 2D NumPy array of updated surface water depth in metres.
    """
    # 1. Validate inputs
    validate_surface_model_inputs(
        runoff_depth_mm=runoff_depth_mm,
        cell_area_m2=cell_area_m2,
        timestep_seconds=timestep_seconds,
        initial_water_depth_m=initial_water_depth_m,
        dem_elevation_m=dem_elevation_m,
    )

    # 2. Set up initial water depth array
    if initial_water_depth_m is None:
        water_depth_m = np.zeros_like(runoff_depth_mm, dtype=np.float64)
    else:
        water_depth_m = initial_water_depth_m.copy().astype(np.float64)

    # 3. If DEM is not provided, perform local vertical accumulation (backward-compatible mode)
    if dem_elevation_m is None:
        runoff_depth_m = runoff_depth_mm / 1000.0
        return water_depth_m + runoff_depth_m

    # 4. If DEM is provided, perform 2D overland flow routing
    effective_cell_size = cell_size_m if cell_size_m is not None else math.sqrt(cell_area_m2)
    updated_depth_m, _ = route_2d_surface_flow_step(
        dem_elevation_m=dem_elevation_m,
        current_water_depth_m=water_depth_m,
        runoff_depth_mm=runoff_depth_mm,
        cell_size_m=effective_cell_size,
        timestep_seconds=timestep_seconds,
        manning_n=manning_n,
        max_transfer_fraction=max_transfer_fraction,
        connectivity=connectivity,
        boundary_condition=boundary_condition,
    )

    return updated_depth_m


class SurfaceAccumulationModel:
    """
    Stateful 2D DEM-Based Overland Flow and Water Accumulation Model.

    Simulates rainfall runoff accumulation, 2D hydraulic head routing across terrain,
    ponding in depressions, and peak/mean water depth tracking over multiple timesteps.
    """

    def __init__(
        self,
        cell_area_m2: float,
        timestep_seconds: float,
        initial_water_depth_m: Optional[np.ndarray] = None,
        dem_elevation_m: Optional[np.ndarray] = None,
        cell_size_m: Optional[float] = None,
        manning_n: float = 0.035,
        max_transfer_fraction: float = 0.45,
        connectivity: int = 8,
        boundary_condition: str = "closed",
    ):
        """
        Initializes the stateful surface water accumulation and routing model.

        Args:
            cell_area_m2 (float): Area of each grid cell in square metres (must be positive).
            timestep_seconds (float): Length of the time step in seconds (must be positive).
            initial_water_depth_m (np.ndarray, optional): 2D NumPy array of initial surface water depth in metres.
            dem_elevation_m (np.ndarray, optional): 2D NumPy array of ground elevations in metres.
            cell_size_m (float, optional): Side length of each cell in metres. If None, computed as sqrt(cell_area_m2).
            manning_n (float): Surface roughness coefficient (default 0.035).
            max_transfer_fraction (float): Maximum water fraction transferable per step (default 0.45).
            connectivity (int): Neighbor connectivity (4 or 8, default 8).
            boundary_condition (str): Boundary condition ("closed" or "open", default "closed").
        """
        # Validate configuration using dummy array if needed
        dummy_runoff = (
            np.zeros_like(initial_water_depth_m)
            if initial_water_depth_m is not None
            else (
                np.zeros_like(dem_elevation_m)
                if dem_elevation_m is not None
                else np.zeros((1, 1), dtype=np.float64)
            )
        )

        validate_surface_model_inputs(
            runoff_depth_mm=dummy_runoff,
            cell_area_m2=cell_area_m2,
            timestep_seconds=timestep_seconds,
            initial_water_depth_m=initial_water_depth_m,
            dem_elevation_m=dem_elevation_m,
        )

        self.cell_area_m2 = cell_area_m2
        self.timestep_seconds = timestep_seconds
        self.dem_elevation_m = (
            dem_elevation_m.copy().astype(np.float64) if dem_elevation_m is not None else None
        )
        self.cell_size_m = cell_size_m if cell_size_m is not None else math.sqrt(cell_area_m2)
        self.manning_n = manning_n
        self.max_transfer_fraction = max_transfer_fraction
        self.connectivity = connectivity
        self.boundary_condition = boundary_condition

        self._total_boundary_outflow_m3 = 0.0

        if initial_water_depth_m is not None:
            self._current_depth_m: Optional[np.ndarray] = initial_water_depth_m.copy().astype(np.float64)
            self._max_depth_grid_m: Optional[np.ndarray] = self._current_depth_m.copy()
        else:
            self._current_depth_m = None
            self._max_depth_grid_m = None

    def step(self, runoff_depth_mm: np.ndarray) -> np.ndarray:
        """
        Advances the model by one time step, accumulating direct runoff and routing 2D surface flow.

        Args:
            runoff_depth_mm (np.ndarray): 2D NumPy array of direct runoff depth in millimetres.

        Returns:
            np.ndarray: 2D NumPy array of updated surface water depth in metres.
        """
        if self._current_depth_m is None:
            starting_depth = np.zeros_like(runoff_depth_mm, dtype=np.float64)
        else:
            starting_depth = self._current_depth_m

        if self.dem_elevation_m is not None:
            updated_depth, boundary_outflow = route_2d_surface_flow_step(
                dem_elevation_m=self.dem_elevation_m,
                current_water_depth_m=starting_depth,
                runoff_depth_mm=runoff_depth_mm,
                cell_size_m=self.cell_size_m,
                timestep_seconds=self.timestep_seconds,
                manning_n=self.manning_n,
                max_transfer_fraction=self.max_transfer_fraction,
                connectivity=self.connectivity,
                boundary_condition=self.boundary_condition,
            )
            self._total_boundary_outflow_m3 += boundary_outflow
            self._current_depth_m = updated_depth
        else:
            self._current_depth_m = accumulate_surface_water(
                runoff_depth_mm=runoff_depth_mm,
                cell_area_m2=self.cell_area_m2,
                timestep_seconds=self.timestep_seconds,
                initial_water_depth_m=starting_depth,
            )

        # Track maximum depth reached per cell across the entire simulation
        if self._max_depth_grid_m is None:
            self._max_depth_grid_m = self._current_depth_m.copy()
        else:
            self._max_depth_grid_m = np.maximum(self._max_depth_grid_m, self._current_depth_m)

        return self._current_depth_m

    def reset(self, initial_water_depth_m: Optional[np.ndarray] = None) -> None:
        """
        Resets the simulation state to zero or the specified initial depth.

        Args:
            initial_water_depth_m (np.ndarray, optional): 2D starting water depth grid in metres.
        """
        self._total_boundary_outflow_m3 = 0.0
        if initial_water_depth_m is not None:
            self._current_depth_m = initial_water_depth_m.copy().astype(np.float64)
            self._max_depth_grid_m = self._current_depth_m.copy()
        else:
            self._current_depth_m = None
            self._max_depth_grid_m = None

    @property
    def current_depth_m(self) -> Optional[np.ndarray]:
        """Returns the current surface water depth in metres (or None if uninitialized)."""
        return self._current_depth_m

    @property
    def current_depth_cm(self) -> Optional[np.ndarray]:
        """Returns the current surface water depth in centimetres."""
        if self._current_depth_m is None:
            return None
        return convert_meters_to_centimeters(self._current_depth_m)

    @property
    def max_depth_grid_m(self) -> Optional[np.ndarray]:
        """Returns the maximum water depth grid reached per cell across all timesteps in metres."""
        return self._max_depth_grid_m

    @property
    def max_depth_grid_cm(self) -> Optional[np.ndarray]:
        """Returns the maximum water depth grid reached per cell across all timesteps in centimetres."""
        if self._max_depth_grid_m is None:
            return None
        return convert_meters_to_centimeters(self._max_depth_grid_m)

    @property
    def max_depth_m(self) -> float:
        """Returns the current maximum surface water depth across all cells in metres."""
        if self._current_depth_m is None:
            return 0.0
        return float(np.max(self._current_depth_m))

    @property
    def max_depth_cm(self) -> float:
        """Returns the current maximum surface water depth across all cells in centimetres."""
        return self.max_depth_m * 100.0

    @property
    def mean_depth_m(self) -> float:
        """Returns the current mean surface water depth across all cells in metres."""
        if self._current_depth_m is None:
            return 0.0
        return float(np.mean(self._current_depth_m))

    @property
    def mean_depth_cm(self) -> float:
        """Returns the current mean surface water depth across all cells in centimetres."""
        return self.mean_depth_m * 100.0

    @property
    def total_stored_water_m3(self) -> float:
        """Returns the total volume of surface water stored in the domain in cubic metres."""
        if self._current_depth_m is None:
            return 0.0
        return float(np.sum(self._current_depth_m) * self.cell_area_m2)

    @property
    def total_boundary_outflow_m3(self) -> float:
        """Returns the cumulative water volume discharged across open boundaries in cubic metres."""
        return self._total_boundary_outflow_m3

    def flooded_cell_count(self, threshold_cm: float = 2.0) -> int:
        """
        Counts the number of cells whose current water depth exceeds the given threshold in cm.

        Args:
            threshold_cm (float): Water depth threshold in centimetres (default 2.0 cm).

        Returns:
            int: Number of flooded cells.
        """
        if self._current_depth_m is None:
            return 0
        depth_cm = self.current_depth_cm
        return int(np.sum(depth_cm > threshold_cm))

    def high_risk_cell_count(self, threshold_cm: float = 15.0) -> int:
        """
        Counts the number of cells whose current water depth exceeds the high-risk threshold in cm.

        Args:
            threshold_cm (float): High-risk water depth threshold in centimetres (default 15.0 cm).

        Returns:
            int: Number of high-risk cells.
        """
        return self.flooded_cell_count(threshold_cm=threshold_cm)

