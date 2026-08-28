"""
Unit tests for DEM-based 2D overland flow routing module (src/flood/routing.py).
"""

import pytest
import numpy as np
from src.flood.routing import (
    calculate_terrain_slope,
    route_surface_flow_step,
    DEMFlowRouter,
)
from src.gis.models import DEMGrid, StudyArea


def make_test_dem(elev_array: np.ndarray, cell_size_m: float = 10.0) -> DEMGrid:
    """Helper to construct a DEMGrid model from a numpy array."""
    study = StudyArea(
        name="Test Study Area",
        crs="EPSG:4326",
        min_lat=22.5,
        max_lat=22.6,
        min_lon=88.4,
        max_lon=88.5,
    )
    n_rows, n_cols = elev_array.shape
    return DEMGrid(
        study_area=study,
        n_rows=n_rows,
        n_cols=n_cols,
        cell_size_m=cell_size_m,
        elevation_values=elev_array.tolist(),
        data_source="TEST DEM",
    )


class TestSlopeCalculation:
    """Tests for terrain slope calculation."""

    def test_flat_terrain_zero_slope(self):
        elev = np.full((10, 10), 5.0, dtype=np.float64)
        slope_mag, max_down = calculate_terrain_slope(elev, cell_size_m=10.0)
        assert np.allclose(slope_mag, 0.0)
        assert np.allclose(max_down, 0.0)

    def test_uniform_slope_gradient(self):
        # Linear slope dropping 1m every 10m cell (slope = 0.1)
        elev = np.zeros((5, 5), dtype=np.float64)
        for r in range(5):
            elev[r, :] = 10.0 - r * 1.0  # Drops North to South

        slope_mag, max_down = calculate_terrain_slope(elev, cell_size_m=10.0)
        # In interior rows, downslope to south neighbor should be 1.0 / 10.0 = 0.1
        assert np.isclose(max_down[1, 2], 0.1)

    def test_invalid_cell_size(self):
        elev = np.ones((4, 4))
        with pytest.raises(ValueError, match="cell_size_m must be strictly positive"):
            calculate_terrain_slope(elev, cell_size_m=-5.0)


class TestWaterFlowDirection:
    """Tests verifying water moves downslope, never uphill, and ponds in depressions."""

    def test_water_flows_from_high_to_low_cell(self):
        # 3x3 grid: center cell is elevated (10m), all outer cells are low (5m)
        elev = np.full((3, 3), 5.0, dtype=np.float64)
        elev[1, 1] = 10.0

        current_water = np.zeros((3, 3), dtype=np.float64)
        runoff_increment = np.zeros((3, 3), dtype=np.float64)
        runoff_increment[1, 1] = 0.10  # 10 cm water added only at high center cell

        updated_water = route_surface_flow_step(
            dem_elevation_m=elev,
            current_water_depth_m=current_water,
            runoff_increment_m=runoff_increment,
            cell_size_m=10.0,
            timestep_seconds=300.0,
        )

        # Center cell should have transferred water to outer lower neighbors
        assert updated_water[1, 1] < 0.10
        # Outer cells should have received water
        assert np.sum(updated_water) > 0.0
        assert updated_water[0, 1] > 0.0  # North neighbor
        assert updated_water[2, 1] > 0.0  # South neighbor
        assert updated_water[1, 0] > 0.0  # West neighbor
        assert updated_water[1, 2] > 0.0  # East neighbor

    def test_water_does_not_flow_uphill(self):
        # 3x3 grid: center cell is low (2m pit), surrounding cells are higher (8m)
        elev = np.full((3, 3), 8.0, dtype=np.float64)
        elev[1, 1] = 2.0  # Pit

        current_water = np.zeros((3, 3), dtype=np.float64)
        runoff_increment = np.zeros((3, 3), dtype=np.float64)
        runoff_increment[1, 1] = 0.05  # 5 cm in the pit

        updated_water = route_surface_flow_step(
            dem_elevation_m=elev,
            current_water_depth_m=current_water,
            runoff_increment_m=runoff_increment,
            cell_size_m=10.0,
            timestep_seconds=300.0,
        )

        # Surrounding higher cells should receive ZERO water from the pit
        assert updated_water[0, 1] == 0.0
        assert updated_water[2, 1] == 0.0
        assert updated_water[1, 0] == 0.0
        assert updated_water[1, 2] == 0.0
        # Pit retains all its water
        assert np.isclose(updated_water[1, 1], 0.05)

    def test_mass_conservation(self):
        # 5x5 grid with random terrain
        rng = np.random.default_rng(42)
        elev = rng.uniform(3.0, 7.0, size=(5, 5))
        current_water = rng.uniform(0.01, 0.05, size=(5, 5))
        runoff_increment = np.full((5, 5), 0.02)  # 2 cm uniform runoff

        initial_total_mass = np.sum(current_water + runoff_increment)

        updated_water = route_surface_flow_step(
            dem_elevation_m=elev,
            current_water_depth_m=current_water,
            runoff_increment_m=runoff_increment,
            cell_size_m=10.0,
            timestep_seconds=300.0,
        )

        final_total_mass = np.sum(updated_water)
        # Total mass should be strictly conserved across internal transfers
        assert np.isclose(initial_total_mass, final_total_mass, atol=1e-10)

    def test_zero_rainfall_no_water_generated(self):
        elev = np.full((5, 5), 4.5, dtype=np.float64)
        current_water = np.zeros((5, 5), dtype=np.float64)
        runoff_increment = np.zeros((5, 5), dtype=np.float64)

        updated_water = route_surface_flow_step(
            dem_elevation_m=elev,
            current_water_depth_m=current_water,
            runoff_increment_m=runoff_increment,
            cell_size_m=10.0,
            timestep_seconds=300.0,
        )

        assert np.allclose(updated_water, 0.0)


class TestDEMFlowRouterClass:
    """Tests for the stateful DEMFlowRouter class."""

    def test_router_step_accumulation(self):
        elev = np.full((4, 4), 4.5, dtype=np.float64)
        dem = make_test_dem(elev)
        router = DEMFlowRouter(dem=dem, timestep_seconds=300.0)

        assert router.max_depth_cm == 0.0
        assert router.mean_depth_cm == 0.0

        # Step 1: 10 mm (1 cm) runoff
        step1_runoff = np.full((4, 4), 10.0, dtype=np.float64)
        router.step(step1_runoff)
        assert np.isclose(router.mean_depth_cm, 1.0)

        # Step 2: another 10 mm runoff
        router.step(step1_runoff)
        assert np.isclose(router.mean_depth_cm, 2.0)

    def test_router_dimension_mismatch(self):
        dem = make_test_dem(np.ones((4, 4)))
        router = DEMFlowRouter(dem=dem)

        with pytest.raises(ValueError, match="must match DEM shape"):
            router.step(np.ones((5, 5)))

    def test_router_negative_runoff_rejection(self):
        dem = make_test_dem(np.ones((4, 4)))
        router = DEMFlowRouter(dem=dem)

        bad_runoff = np.full((4, 4), -5.0)
        with pytest.raises(ValueError, match="cannot contain negative values"):
            router.step(bad_runoff)
