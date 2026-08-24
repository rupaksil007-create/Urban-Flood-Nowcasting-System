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
