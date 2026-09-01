"""
Integration tests for the Flood Simulation API (POST /api/flood/simulate and GET /api/flood/current).
"""

from fastapi.testclient import TestClient
from src.api.main import app

client = TestClient(app)


class TestSimulationAPI:
    """Tests verifying simulation API endpoints."""

    def test_post_simulate_default(self):
        payload = {
            "rainfall_mm_hr": 45.0,
            "forecast_minutes": 60,
            "timestep_minutes": 30,
        }
        response = client.post("/api/flood/simulate", json=payload)
        assert response.status_code == 200
        data = response.json()

        assert "simulation_id" in data
        assert "timeline" in data
        assert len(data["timeline"]) == 3  # T+0, T+30, T+60
        assert "statistics" in data
        assert "risk_summary" in data
        assert "bounds" in data

    def test_post_simulate_with_timeseries(self):
        payload = {
            "rainfall_forecast": [30.0, 45.0, 60.0],
            "forecast_minutes": 90,
            "timestep_minutes": 30,
        }
        response = client.post("/api/flood/simulate", json=payload)
        assert response.status_code == 200
        data = response.json()
        assert len(data["timeline"]) == 4

    def test_post_simulate_negative_rainfall_rejected(self):
        payload = {
            "rainfall_mm_hr": -20.0,
            "forecast_minutes": 60,
        }
        response = client.post("/api/flood/simulate", json=payload)
        assert response.status_code in [400, 422]

    def test_get_flood_current_backward_compatibility(self):
        response = client.get("/api/flood/current?rainfall_mm_hr=45&forecast_minutes=60")
        assert response.status_code == 200
        data = response.json()
        assert "max_depth_cm" in data
        assert "mean_depth_cm" in data
        assert "runoff_depth_mm" in data
        assert "high_risk_locations" in data
        assert "data_status" in data
        assert "road_depths" in data
        assert "node_depths" in data

    def test_get_flood_current_spatial_grid_output(self):
        """Verify the 2D surface-water depth grid is returned in a clean, frontend-safe format."""
        response = client.get("/api/flood/current?rainfall_mm_hr=45&forecast_minutes=60")
        assert response.status_code == 200
        data = response.json()

        # 1. Grid dimension and shape fields
        assert "n_rows" in data
        assert "n_cols" in data
        assert "grid_shape" in data
        assert isinstance(data["n_rows"], int) and data["n_rows"] > 0
        assert isinstance(data["n_cols"], int) and data["n_cols"] > 0
        assert data["grid_shape"] == [data["n_rows"], data["n_cols"]]

        # 2. Geographic bounds
        assert "bounds" in data
        bounds = data["bounds"]
        assert "min_lat" in bounds and "max_lat" in bounds
        assert "min_lon" in bounds and "max_lon" in bounds
        assert bounds["min_lat"] < bounds["max_lat"]
        assert bounds["min_lon"] < bounds["max_lon"]

        # 3. 2D depth grid in cm (JSON-compatible lists, not numpy arrays)
        assert "depth_grid" in data or "depth_grid_cm" in data
        depth_grid = data.get("depth_grid_cm") or data.get("depth_grid")
        assert isinstance(depth_grid, list)
        assert len(depth_grid) == data["n_rows"]
        for row in depth_grid:
            assert isinstance(row, list)
            assert len(row) == data["n_cols"]
            for cell_val in row:
                assert isinstance(cell_val, (int, float))
                assert cell_val >= 0.0

    def test_get_gis_dem(self):
        """Verify the DEM elevation grid endpoint."""
        response = client.get("/api/gis/dem")
        assert response.status_code == 200
        data = response.json()
        assert "n_rows" in data
        assert "n_cols" in data
        assert "elevation_grid" in data
        assert "min_elevation_m" in data
        assert "max_elevation_m" in data
        assert "mean_elevation_m" in data
        assert "bounds" in data

    def test_get_hydraulics_summary(self):
        """Verify the hydraulic status endpoint."""
        response = client.get("/api/hydraulics/summary?rainfall_mm_hr=45&forecast_minutes=60")
        assert response.status_code == 200
        data = response.json()
        assert "total_inflow_m3_s" in data
        assert "total_conveyed_m3_s" in data
        assert "total_surcharge_m3_s" in data
        assert "overloaded_nodes_count" in data
        assert "overloaded_edges_count" in data
        assert "total_pipe_capacity_m3_s" in data


