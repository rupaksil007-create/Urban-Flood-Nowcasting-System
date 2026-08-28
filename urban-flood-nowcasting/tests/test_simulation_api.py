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
