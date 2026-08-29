import pytest
import numpy as np
from pydantic import ValidationError
from src.flood.surface_model import (
    accumulate_surface_water,
    convert_meters_to_centimeters,
    SurfaceAccumulationModel
)

def test_zero_runoff():
    """Verify that a 3x3 grid with zero runoff yields all zero water depths."""
    runoff = np.zeros((3, 3), dtype=np.float64)
    result = accumulate_surface_water(
        runoff_depth_mm=runoff,
        cell_area_m2=10.0,
        timestep_seconds=60.0
    )
    expected = np.zeros((3, 3), dtype=np.float64)
    assert np.allclose(result, expected)
    assert result.shape == (3, 3)

def test_single_cell_runoff():
    """Verify that runoff in a single cell is correctly accumulated and converted to metres."""
    runoff = np.zeros((3, 3), dtype=np.float64)
    runoff[1, 1] = 50.0  # 50.0 mm of runoff in center cell
    
    result = accumulate_surface_water(
        runoff_depth_mm=runoff,
        cell_area_m2=10.0,
        timestep_seconds=60.0
    )
    
    # 50.0 mm = 0.05 m
    expected = np.zeros((3, 3), dtype=np.float64)
    expected[1, 1] = 0.05
    
    assert np.allclose(result, expected)

def test_multiple_cell_runoff():
    """Verify multiple cells with runoff are correctly accumulated."""
    runoff = np.array([
        [10.0,  0.0, 20.0],
        [ 0.0, 15.0,  0.0],
        [30.0,  5.0,  0.0]
    ], dtype=np.float64)
    
    result = accumulate_surface_water(
        runoff_depth_mm=runoff,
        cell_area_m2=25.0,
        timestep_seconds=120.0
    )
    
    expected = runoff / 1000.0  # Conversion to metres
    assert np.allclose(result, expected)

def test_initial_water_depth():
    """Verify that new runoff is correctly added to pre-existing water depths."""
    initial_depth = np.array([
        [0.01, 0.02, 0.03],
        [0.00, 0.05, 0.01],
        [0.10, 0.00, 0.02]
    ], dtype=np.float64)
    
    runoff = np.array([
        [10.0, 20.0,  0.0],
        [ 5.0, 10.0, 15.0],
        [ 0.0,  0.0, 30.0]
    ], dtype=np.float64)
    
    result = accumulate_surface_water(
        runoff_depth_mm=runoff,
        cell_area_m2=10.0,
        timestep_seconds=60.0,
        initial_water_depth_m=initial_depth
    )
    
    # Expected: initial + runoff/1000
    expected = initial_depth + (runoff / 1000.0)
    assert np.allclose(result, expected)

def test_invalid_dimensions():
    """Verify that dimension mismatches and incorrect grid ranks raise ValueErrors."""
    # 1. 3x3 runoff and 2x2 initial depth
    runoff = np.zeros((3, 3), dtype=np.float64)
    initial_depth_bad = np.zeros((2, 2), dtype=np.float64)
    with pytest.raises(ValueError, match="shape.*must match"):
        accumulate_surface_water(
            runoff_depth_mm=runoff,
            cell_area_m2=10.0,
            timestep_seconds=60.0,
            initial_water_depth_m=initial_depth_bad
        )
        
    # 2. Runoff grid is 1D (should raise ValueError)
    runoff_1d = np.zeros((9,), dtype=np.float64)
    with pytest.raises(ValueError, match="must be a 2D grid"):
        accumulate_surface_water(
            runoff_depth_mm=runoff_1d,
            cell_area_m2=10.0,
            timestep_seconds=60.0
        )
        
    # 3. Runoff grid is 3D (should raise ValueError)
    runoff_3d = np.zeros((3, 3, 1), dtype=np.float64)
    with pytest.raises(ValueError, match="must be a 2D grid"):
        accumulate_surface_water(
            runoff_depth_mm=runoff_3d,
            cell_area_m2=10.0,
            timestep_seconds=60.0
        )

def test_negative_values():
    """Verify that negative inputs trigger appropriate errors."""
    runoff_valid = np.zeros((3, 3), dtype=np.float64)
    runoff_negative = np.zeros((3, 3), dtype=np.float64)
    runoff_negative[0, 0] = -1.0
    
    initial_negative = np.zeros((3, 3), dtype=np.float64)
    initial_negative[0, 0] = -0.05
    
    # 1. Runoff contains negative values
    with pytest.raises(ValueError, match="runoff_depth_mm cannot contain negative values"):
        accumulate_surface_water(
            runoff_depth_mm=runoff_negative,
            cell_area_m2=10.0,
            timestep_seconds=60.0
        )
        
    # 2. Initial depth contains negative values
    with pytest.raises(ValueError, match="initial_water_depth_m cannot contain negative values"):
        accumulate_surface_water(
            runoff_depth_mm=runoff_valid,
            cell_area_m2=10.0,
            timestep_seconds=60.0,
            initial_water_depth_m=initial_negative
        )
        
    # 3. Cell area is negative or zero (Pydantic ValidationError)
    with pytest.raises(ValidationError):
        accumulate_surface_water(
            runoff_depth_mm=runoff_valid,
            cell_area_m2=-5.0,
            timestep_seconds=60.0
        )
    with pytest.raises(ValidationError):
        accumulate_surface_water(
            runoff_depth_mm=runoff_valid,
            cell_area_m2=0.0,
            timestep_seconds=60.0
        )
        
    # 4. Timestep is negative or zero (Pydantic ValidationError)
    with pytest.raises(ValidationError):
        accumulate_surface_water(
            runoff_depth_mm=runoff_valid,
            cell_area_m2=10.0,
            timestep_seconds=-10.0
        )
    with pytest.raises(ValidationError):
        accumulate_surface_water(
            runoff_depth_mm=runoff_valid,
            cell_area_m2=10.0,
            timestep_seconds=0.0
        )

def test_type_errors():
    """Verify that non-array inputs for grid parameters raise TypeErrors."""
    # Runoff is a list, not ndarray
    with pytest.raises(TypeError, match="must be a numpy ndarray"):
        accumulate_surface_water(
            runoff_depth_mm=[[0.0, 0.0], [0.0, 0.0]],  # type: ignore
            cell_area_m2=10.0,
            timestep_seconds=60.0
        )

def test_metre_to_centimetre_conversion():
    """Verify conversion of water depth from metres to centimetres."""
    depths_m = np.array([
        [0.0, 0.05],
        [0.12, 1.5]
    ], dtype=np.float64)
    
    depths_cm = convert_meters_to_centimeters(depths_m)
    expected = np.array([
        [0.0, 5.0],
        [12.0, 150.0]
    ], dtype=np.float64)
    
    assert np.allclose(depths_cm, expected)
    
    # Verify TypeError is raised for non-ndarray input
    with pytest.raises(TypeError, match="must be a numpy ndarray"):
        convert_meters_to_centimeters([[0.0]]  # type: ignore
        )

def test_stateful_multiple_steps():
    """Verify the stateful SurfaceAccumulationModel correctly accumulates over sequential steps."""
    cell_area = 20.0
    timestep = 300.0
    
    # Step 0: Initialize with None (starts blank on first step)
    model = SurfaceAccumulationModel(cell_area_m2=cell_area, timestep_seconds=timestep)
    assert model.current_depth_m is None
    assert model.current_depth_cm is None
    
    # Step 1: Runoff is 10.0 mm everywhere
    r1 = np.ones((3, 3), dtype=np.float64) * 10.0
    d1 = model.step(r1)
    
    assert np.allclose(d1, 0.01)
    assert np.allclose(model.current_depth_m, 0.01)
    assert np.allclose(model.current_depth_cm, 1.0)
    
    # Step 2: Runoff is 5.0 mm everywhere
    r2 = np.ones((3, 3), dtype=np.float64) * 5.0
    d2 = model.step(r2)
    
    # Cumulative depth should be 0.01 + 0.005 = 0.015 m
    assert np.allclose(d2, 0.015)
    assert np.allclose(model.current_depth_m, 0.015)
    assert np.allclose(model.current_depth_cm, 1.5)
    
    # Verify initialized with custom starting grid
    init_grid = np.ones((3, 3), dtype=np.float64) * 0.1
    model_init = SurfaceAccumulationModel(
        cell_area_m2=cell_area,
        timestep_seconds=timestep,
        initial_water_depth_m=init_grid
    )
    assert np.allclose(model_init.current_depth_m, 0.1)
    assert np.allclose(model_init.current_depth_cm, 10.0)
    
    # Advance initialized model by a step
    d_init_1 = model_init.step(r1)
    # Expected: 0.1 + 0.01 = 0.11 m
    assert np.allclose(d_init_1, 0.11)


# =========================================================================
# 2D DEM Overland Flow Routing Tests
# =========================================================================

def test_water_conservation_arbitrary_terrain():
    """
    Verify strict mass conservation across 2D routing steps:
    water_before + incoming_runoff == water_after
    """
    rng = np.random.default_rng(123)
    dem = rng.uniform(2.0, 10.0, size=(6, 6))
    initial_water = rng.uniform(0.0, 0.05, size=(6, 6))
    runoff_mm = rng.uniform(5.0, 30.0, size=(6, 6))

    cell_area = 100.0
    dt = 300.0

    # Total water mass before in cubic metres
    water_before_m3 = np.sum(initial_water) * cell_area
    runoff_incoming_m3 = np.sum(runoff_mm / 1000.0) * cell_area
    expected_total_m3 = water_before_m3 + runoff_incoming_m3

    result = accumulate_surface_water(
        runoff_depth_mm=runoff_mm,
        cell_area_m2=cell_area,
        timestep_seconds=dt,
        initial_water_depth_m=initial_water,
        dem_elevation_m=dem,
        boundary_condition="closed",
    )

    actual_total_m3 = np.sum(result) * cell_area
    assert np.isclose(expected_total_m3, actual_total_m3, atol=1e-10)
    assert np.all(result >= 0.0)


def test_deterministic_sloped_dem_downhill_propagation():
    """
    Test deterministic sloped DEM as specified in requirements:
    100  99  98
     99  98  97
     98  97  96

    Inject water into upper-left cell [0, 0] and verify downhill propagation.
    """
    dem = np.array([
        [100.0,  99.0,  98.0],
        [ 99.0,  98.0,  97.0],
        [ 98.0,  97.0,  96.0],
    ], dtype=np.float64)

    # Initial state: dry everywhere
    initial_water = np.zeros((3, 3), dtype=np.float64)

    # Inject 100 mm (0.1 m) of runoff only at [0, 0] (upper-left)
    runoff = np.zeros((3, 3), dtype=np.float64)
    runoff[0, 0] = 100.0

    model = SurfaceAccumulationModel(
        cell_area_m2=25.0,
        timestep_seconds=60.0,
        dem_elevation_m=dem,
        initial_water_depth_m=initial_water,
        connectivity=8,
    )

    # Step 1
    d1 = model.step(runoff)

    # Water at [0, 0] must have moved downhill
    assert d1[0, 0] < 0.10, "Upper-left cell should have lost water to downslope neighbors"
    assert d1[0, 1] > 0.0, "East neighbor [0, 1] should have received water"
    assert d1[1, 0] > 0.0, "South neighbor [1, 0] should have received water"
    assert d1[1, 1] > 0.0, "South-East neighbor [1, 1] should have received water"

    # Total mass must be strictly conserved
    total_water_m3 = model.total_stored_water_m3
    expected_water_m3 = (100.0 / 1000.0) * 25.0
    assert np.isclose(total_water_m3, expected_water_m3, atol=1e-10)

    # Step through additional dry timesteps to watch water flow to lowest cell [2, 2]
    zero_runoff = np.zeros((3, 3), dtype=np.float64)
    for _ in range(10):
        model.step(zero_runoff)

    # Lowest corner cell [2, 2] should now hold significant accumulated water
    assert model.current_depth_m[2, 2] > 0.0
    # Mass still conserved
    assert np.isclose(model.total_stored_water_m3, expected_water_m3, atol=1e-10)


def test_ponding_in_depression_sink():
    """
    Test depression pit DEM as specified in requirements:
    100 100 100
    100  90 100
    100 100 100

    Verify that water in the center depression ponds there without disappearing,
    and runoff from rim cells flows down and accumulates into the center depression.
    """
    dem = np.array([
        [100.0, 100.0, 100.0],
        [100.0,  90.0, 100.0],
        [100.0, 100.0, 100.0],
    ], dtype=np.float64)

    # Scenario A: Water injected directly into the pit [1, 1]
    runoff_pit = np.zeros((3, 3), dtype=np.float64)
    runoff_pit[1, 1] = 50.0  # 50 mm in pit

    model_pit = SurfaceAccumulationModel(
        cell_area_m2=100.0,
        timestep_seconds=60.0,
        dem_elevation_m=dem,
    )
    d_pit = model_pit.step(runoff_pit)

    # Pit retains ALL its water (no neighbor has lower hydraulic head)
    assert np.isclose(d_pit[1, 1], 0.05)
    # Outer higher cells must receive zero water from the pit (no uphill flow)
    assert np.all(d_pit[dem == 100.0] == 0.0)

    # Scenario B: Uniform rainfall across all cells
    runoff_uniform = np.full((3, 3), 20.0, dtype=np.float64)  # 20 mm = 0.02 m
    model_uniform = SurfaceAccumulationModel(
        cell_area_m2=100.0,
        timestep_seconds=60.0,
        dem_elevation_m=dem,
    )
    model_uniform.step(runoff_uniform)

    # Step through several timesteps with zero additional rain to allow overland drainage into pit
    zero_rain = np.zeros((3, 3), dtype=np.float64)
    for _ in range(5):
        model_uniform.step(zero_rain)

    # Pit depth must have accumulated significantly above 0.02 m due to rim inflow
    assert model_uniform.current_depth_m[1, 1] > 0.02
    # Surrounding cells must have drained into the pit
    assert np.all(model_uniform.current_depth_m[dem == 100.0] < 0.02)
    # Total mass across all 9 cells conserved: 9 cells * 0.02m * 100m² = 18 m³
    assert np.isclose(model_uniform.total_stored_water_m3, 18.0, atol=1e-10)


def test_no_negative_water_depths():
    """Verify that water depth is strictly non-negative under steep slopes and high timesteps."""
    dem = np.array([
        [100.0, 50.0],
        [ 20.0,  0.0],
    ], dtype=np.float64)

    initial_depth = np.array([
        [0.001, 0.0],
        [0.0,   0.0],
    ], dtype=np.float64)

    runoff = np.zeros((2, 2), dtype=np.float64)

    # Large timestep
    result = accumulate_surface_water(
        runoff_depth_mm=runoff,
        cell_area_m2=10.0,
        timestep_seconds=3600.0,
        initial_water_depth_m=initial_depth,
        dem_elevation_m=dem,
    )

    assert np.all(result >= 0.0)
    assert not np.any(np.isnan(result))


def test_zero_rainfall_and_dry_domain():
    """Verify that a completely dry terrain with zero rainfall produces zero water."""
    dem = np.array([
        [5.0, 4.0],
        [3.0, 2.0],
    ], dtype=np.float64)

    runoff = np.zeros((2, 2), dtype=np.float64)
    result = accumulate_surface_water(
        runoff_depth_mm=runoff,
        cell_area_m2=20.0,
        timestep_seconds=300.0,
        dem_elevation_m=dem,
    )

    assert np.allclose(result, 0.0)


def test_uniform_dem_with_uniform_runoff():
    """
    On a perfectly flat terrain with uniform runoff, hydraulic head gradients are zero,
    so water depth remains uniform across all cells.
    """
    dem = np.full((4, 4), 10.0, dtype=np.float64)
    runoff = np.full((4, 4), 30.0, dtype=np.float64)  # 30 mm = 0.03 m

    model = SurfaceAccumulationModel(
        cell_area_m2=50.0,
        timestep_seconds=300.0,
        dem_elevation_m=dem,
    )
    d = model.step(runoff)

    assert np.allclose(d, 0.03)
    assert np.isclose(model.max_depth_cm, 3.0)
    assert np.isclose(model.mean_depth_cm, 3.0)


def test_spatially_variable_runoff():
    """Verify the model accepts spatially variable runoff across grid cells."""
    dem = np.full((3, 3), 5.0, dtype=np.float64)
    runoff = np.array([
        [10.0, 20.0, 30.0],
        [40.0, 50.0, 60.0],
        [70.0, 80.0, 90.0],
    ], dtype=np.float64)

    model = SurfaceAccumulationModel(
        cell_area_m2=25.0,
        timestep_seconds=60.0,
        dem_elevation_m=dem,
    )
    d = model.step(runoff)

    # On flat terrain with hydraulic head differences, water will start diffusing outward
    # Total mass must be exactly sum of runoff
    expected_vol = np.sum(runoff / 1000.0) * 25.0
    assert np.isclose(model.total_stored_water_m3, expected_vol, atol=1e-10)
    assert np.all(d >= 0.0)


def test_neighbor_connectivity_4_vs_8():
    """
    Verify 4-neighbor vs 8-neighbor connectivity:
    On a terrain sloping only diagonally, 4-neighbor connectivity routes via cardinal paths,
    while 8-neighbor routes directly along the diagonal.
    """
    dem = np.array([
        [10.0, 10.0],
        [10.0,  5.0],
    ], dtype=np.float64)

    # 10 mm in top-left [0, 0]
    runoff = np.zeros((2, 2), dtype=np.float64)
    runoff[0, 0] = 10.0

    # 4-connectivity: [0, 0] connects to [0, 1] and [1, 0] (both elev 10.0).
    # Since head at [0, 0] (10.01) is slightly above [0, 1] (10.0), it can flow to cardinal neighbors.
    res_4 = accumulate_surface_water(
        runoff_depth_mm=runoff,
        cell_area_m2=10.0,
        timestep_seconds=60.0,
        dem_elevation_m=dem,
        connectivity=4,
    )

    # 8-connectivity: [0, 0] also directly connects diagonally to [1, 1] (elev 5.0).
    res_8 = accumulate_surface_water(
        runoff_depth_mm=runoff,
        cell_area_m2=10.0,
        timestep_seconds=60.0,
        dem_elevation_m=dem,
        connectivity=8,
    )

    # 8-connectivity routes directly to diagonal low cell [1, 1]
    assert res_8[1, 1] > res_4[1, 1]
    # Both conserve mass
    assert np.isclose(np.sum(res_4), np.sum(res_8))


def test_hydraulic_head_backwater_influence():
    """
    Verify that flow direction is driven by Hydraulic Head H = DEM + Depth:
    If a lower ground cell has deep water making its head higher, water does NOT flow into it.
    """
    # Cell 0 is ground elev 5.0, Cell 1 is ground elev 4.0
    dem = np.array([[5.0, 4.0]], dtype=np.float64)

    # Cell 0 has 0.1m depth (H = 5.1m)
    # Cell 1 has 2.0m depth (H = 6.0m)
    initial_depth = np.array([[0.1, 2.0]], dtype=np.float64)
    runoff = np.zeros((1, 2), dtype=np.float64)

    res = accumulate_surface_water(
        runoff_depth_mm=runoff,
        cell_area_m2=10.0,
        timestep_seconds=60.0,
        initial_water_depth_m=initial_depth,
        dem_elevation_m=dem,
    )

    # Water should flow from Cell 1 (Head 6.0m) to Cell 0 (Head 5.1m) despite Cell 0 having higher ground!
    assert res[0, 0] > initial_depth[0, 0], "Cell 0 should have gained water due to higher hydraulic head in Cell 1"
    assert res[0, 1] < initial_depth[0, 1], "Cell 1 should have lost water"
    assert np.isclose(np.sum(res), np.sum(initial_depth), atol=1e-10)


def test_stateful_model_tracking_and_statistics():
    """Verify stateful model tracking: max_depth_grid, mean/max depth, flooded cell counts."""
    dem = np.array([
        [10.0,  9.0],
        [ 9.0,  8.0],
    ], dtype=np.float64)

    model = SurfaceAccumulationModel(
        cell_area_m2=100.0,
        timestep_seconds=60.0,
        dem_elevation_m=dem,
    )

    # Initially None
    assert model.current_depth_m is None
    assert model.max_depth_grid_m is None
    assert model.max_depth_cm == 0.0
    assert model.mean_depth_cm == 0.0
    assert model.flooded_cell_count() == 0

    # Step 1: 50 mm (5 cm) runoff everywhere
    r1 = np.full((2, 2), 50.0, dtype=np.float64)
    model.step(r1)

    assert model.current_depth_m is not None
    assert model.max_depth_grid_m is not None
    assert model.max_depth_cm > 0.0
    assert model.mean_depth_cm > 0.0
    assert model.flooded_cell_count(threshold_cm=2.0) == 4

    # Peak depth tracking
    peak_grid = model.max_depth_grid_m.copy()

    # Step 2: Dry step (water routes to lowest corner [1, 1])
    r2 = np.zeros((2, 2), dtype=np.float64)
    model.step(r2)

    # Lowest cell depth increases
    assert model.current_depth_m[1, 1] >= peak_grid[1, 1]
    # max_depth_grid reflects the maximum across all steps
    assert np.all(model.max_depth_grid_m >= model.current_depth_m)

    # Reset
    model.reset()
    assert model.current_depth_m is None
    assert model.max_depth_grid_m is None

