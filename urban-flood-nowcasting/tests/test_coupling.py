"""
Unit tests for Bidirectional 1D/2D Surface-Drainage Coupling (src/flood/coupling.py).
"""

import pytest
import numpy as np
from src.gis.models import DEMGrid, StudyArea
from src.drainage.models import DrainageNode, DrainageEdge
from src.drainage.network import DrainageNetwork
from src.flood.coupling import SurfaceDrainageCoupler


def make_test_dem_grid(elev: np.ndarray, cell_size_m: float = 10.0) -> DEMGrid:
    study = StudyArea(
        name="Test Coupled Area",
        crs="EPSG:4326",
        min_lat=22.5,
        max_lat=22.6,
        min_lon=88.4,
        max_lon=88.5,
    )
    return DEMGrid(
        study_area=study,
        n_rows=elev.shape[0],
        n_cols=elev.shape[1],
        cell_size_m=cell_size_m,
        elevation_values=elev.tolist(),
        data_source="TEST COUPLED DEM",
    )


class TestSurfaceDrainageCoupling:
    """Tests verifying 1D-2D coupling, inlet intake, and surcharge feedback."""

    def test_inlet_reduces_surface_water(self):
        # 3x3 flat terrain
        elev = np.full((3, 3), 5.0, dtype=np.float64)
        dem = make_test_dem_grid(elev, cell_size_m=10.0)  # Area = 100 m2

        net = DrainageNetwork("Test Net")
        # Add inlet at center cell (row=1, col=1) with 0.5 m3/s capacity
        net.add_node(DrainageNode(id="IN-1", x=0, y=0, elevation=5.0, node_type="inlet", max_capacity=0.5, grid_row=1, grid_col=1))
        net.add_node(DrainageNode(id="OUT-1", x=1, y=0, elevation=4.0, node_type="outfall", max_capacity=1.0, grid_row=2, grid_col=2))
        net.add_edge(DrainageEdge(id="P-1", upstream_node="IN-1", downstream_node="OUT-1", length=50, slope=0.01, diameter=0.6, capacity=0.5))

        coupler = SurfaceDrainageCoupler(
            dem=dem,
            drainage_network=net,
            timestep_seconds=60.0,
        )

        # Apply uniform 20 mm (2 cm) runoff
        runoff_mm = np.full((3, 3), 20.0, dtype=np.float64)
        depth_m, summary = coupler.step(runoff_mm)

        # Center cell (1,1) should have lost water into the inlet compared to non-inlet cell (0,0)
        assert depth_m[1, 1] < depth_m[0, 0]
        assert summary["total_inflow_m3_s"] > 0.0

    def test_surcharge_increases_local_surface_depth(self):
        # 3x3 flat terrain with an overwhelmed pipe
        elev = np.full((3, 3), 5.0, dtype=np.float64)
        dem = make_test_dem_grid(elev, cell_size_m=10.0)  # Cell area = 100 m2

        net = DrainageNetwork("Bottleneck Net")
        # Inlet with huge intake (5 m3/s) but outgoing pipe with tiny capacity (0.01 m3/s)
        net.add_node(DrainageNode(id="MH-1", x=0, y=0, elevation=5.0, node_type="inlet", max_capacity=5.0, grid_row=1, grid_col=1))
        net.add_node(DrainageNode(id="OUT-1", x=1, y=0, elevation=4.0, node_type="outfall", max_capacity=5.0, grid_row=2, grid_col=2))
        net.add_edge(DrainageEdge(id="TINY-PIPE", upstream_node="MH-1", downstream_node="OUT-1", length=50, slope=0.01, diameter=0.1, capacity=0.01))

        coupler = SurfaceDrainageCoupler(
            dem=dem,
            drainage_network=net,
            timestep_seconds=60.0,
        )

        # Heavy runoff of 50 mm
        runoff_mm = np.full((3, 3), 50.0, dtype=np.float64)
        depth_m, summary = coupler.step(runoff_mm)

        # Surcharge should have occurred at MH-1
        assert summary["total_surcharge_m3_s"] > 0.0
        assert summary["overloaded_nodes_count"] >= 1
        assert summary["overloaded_nodes"][0]["node_id"] == "MH-1"

    def test_zero_runoff_dry_system(self):
        elev = np.full((3, 3), 5.0, dtype=np.float64)
        dem = make_test_dem_grid(elev, cell_size_m=10.0)

        coupler = SurfaceDrainageCoupler(dem=dem, timestep_seconds=60.0)
        runoff_zero = np.zeros((3, 3), dtype=np.float64)
        depth_m, summary = coupler.step(runoff_zero)

        assert np.allclose(depth_m, 0.0)
        assert summary["total_inflow_m3_s"] == 0.0
        assert summary["total_surcharge_m3_s"] == 0.0
