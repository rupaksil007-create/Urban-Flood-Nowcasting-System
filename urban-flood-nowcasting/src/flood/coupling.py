"""
Bidirectional 1D/2D Surface-Drainage Hydraulic Coupling Module for FLOOD PULSE.

Couples the 2D DEM-based overland flow routing with the 1D directed-graph
stormwater pipe network.

=============================================================================
COUPLING MECHANISM & MATHEMATICAL FORMULATION:
=============================================================================
1. Surface Inlet Capture (2D Surface → 1D Drainage):
   At each grid cell containing a drainage inlet:
     V_available = h_surface(r, c) * A_cell
     Q_available = V_available / Δt
     Q_captured  = min(Q_available, Q_inlet_max)
     Δh_intake   = (Q_captured * Δt) / A_cell
     h_surface(r, c) ← max(0, h_surface(r, c) - Δh_intake)

2. Pipe Graph Flow Routing (1D Conveyance):
   Captured inflows route through pipe conduits according to Manning's gravity capacity.

3. Manhole Surcharge / Overflow (1D Drainage → 2D Surface):
   When pipe or node capacity is overwhelmed (Q_arrival > Q_conveyance):
     Q_surcharge = Q_arrival - Q_conveyance
     Δh_surch    = (Q_surcharge * Δt) / A_cell
     h_surface(r_node, c_node) ← h_surface(r_node, c_node) + Δh_surch

4. Mass Conservation:
   Total water volume in the combined system is conserved:
     V_total(t+Δt) = V_total(t) + V_runoff(t) - V_outfall_discharged(t)
=============================================================================
"""

from __future__ import annotations

from typing import Dict, Any, List, Optional, Tuple
import numpy as np

from src.gis.models import DEMGrid
from src.flood.routing import DEMFlowRouter
from src.drainage.network import DrainageNetwork, build_synthetic_drainage_network


class SurfaceDrainageCoupler:
    """
    Orchestrates bidirectional 1D-2D coupling between surface overland flow and subsurface pipes.
    """

    def __init__(
        self,
        dem: DEMGrid,
        drainage_network: Optional[DrainageNetwork] = None,
        timestep_seconds: float = 300.0,
        manning_n: float = 0.035,
        initial_water_depth_m: Optional[np.ndarray] = None,
    ):
        self.dem = dem
        self.cell_size_m = dem.cell_size_m
        self.cell_area_m2 = dem.cell_size_m ** 2
        self.timestep_seconds = timestep_seconds
        self.drainage_network = drainage_network or build_synthetic_drainage_network(
            n_rows=dem.n_rows,
            n_cols=dem.n_cols,
        )

        # Initialize the 2D DEM overland flow router
        self.router = DEMFlowRouter(
            dem=dem,
            timestep_seconds=timestep_seconds,
            manning_n=manning_n,
            initial_water_depth_m=initial_water_depth_m,
        )

    @property
    def current_depth_m(self) -> np.ndarray:
        return self.router.current_depth_m

    @property
    def current_depth_cm(self) -> np.ndarray:
        return self.router.current_depth_cm

    @property
    def max_depth_cm(self) -> float:
        return self.router.max_depth_cm

    @property
    def mean_depth_cm(self) -> float:
        return self.router.mean_depth_cm

    def step(
        self,
        runoff_depth_mm: np.ndarray,
    ) -> Tuple[np.ndarray, Dict[str, Any]]:
        """
        Advances the coupled simulation by one timestep.

        Args:
            runoff_depth_mm: 2D array of incoming direct runoff depth in mm.

        Returns:
            Tuple of (updated_depth_m, drainage_routing_summary).
        """
        # Step 1: 2D Surface Overland Flow Routing with direct runoff
        self.router.step(runoff_depth_mm)
        surface_depth_m = self.router.current_depth_m

        # Step 2: Surface Water Intake at Drainage Inlets
        nodal_inflows: Dict[str, float] = {}

        for nid, node in self.drainage_network.nodes.items():
            r = node.grid_row
            c = node.grid_col
            if r is None or c is None or r < 0 or r >= self.dem.n_rows or c < 0 or c >= self.dem.n_cols:
                continue

            # Only inlet, manhole, and junction nodes intake surface water directly
            if node.node_type in ("inlet", "manhole", "junction"):
                avail_depth_m = surface_depth_m[r, c]
                if avail_depth_m > 0.0005:  # > 0.5 mm water
                    avail_vol_m3 = avail_depth_m * self.cell_area_m2
                    avail_flow_m3_s = avail_vol_m3 / self.timestep_seconds
                    
                    # Capture rate limited by inlet capacity
                    capture_flow_m3_s = min(avail_flow_m3_s, node.max_capacity)
                    nodal_inflows[nid] = capture_flow_m3_s

                    # Deduct captured water from surface grid
                    deducted_depth_m = (capture_flow_m3_s * self.timestep_seconds) / self.cell_area_m2
                    surface_depth_m[r, c] = max(0.0, surface_depth_m[r, c] - deducted_depth_m)

        # Step 3: Route Inflows Through the 1D Pipe Graph
        drainage_summary = self.drainage_network.route_inflows(nodal_inflows)

        # Step 4: Surcharge / Overflow Injection Back onto Surface Grid
        for nid, node in self.drainage_network.nodes.items():
            if node.surcharged_flow_m3_s > 0.0:
                r = node.grid_row
                c = node.grid_col
                if r is not None and c is not None and 0 <= r < self.dem.n_rows and 0 <= c < self.dem.n_cols:
                    surcharge_vol_m3 = node.surcharged_flow_m3_s * self.timestep_seconds
                    surcharge_depth_m = surcharge_vol_m3 / self.cell_area_m2
                    surface_depth_m[r, c] += surcharge_depth_m

        return surface_depth_m, drainage_summary
