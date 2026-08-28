"""
Integration tests for the flood simulation pipeline.

Tests verify the end-to-end flow:
    rainfall input → SCS-CN runoff → surface accumulation → flood result → API

These tests exercise the real calculation pipeline, NOT mocked data.
"""

import pytest
import numpy as np
from pydantic import ValidationError
from fastapi.testclient import TestClient

from src.flood.pipeline import run_flood_pipeline
from src.api.main import app

client = TestClient(app)


# =========================================================================
# Pipeline Unit Tests
# =========================================================================

class TestPipelineBasic:
    """Core pipeline execution tests."""

    def test_pipeline_returns_all_required_keys(self):
        """Verify the result dict contains every required key."""
        result = run_flood_pipeline(rainfall_mm_hr=45.0, forecast_minutes=60)
        required_keys = {
            "timestamp",
            "rainfall_mm_hr",
            "forecast_minutes",
            "curve_number",
            "runoff_depth_mm",
            "max_depth_cm",
            "mean_depth_cm",
            "high_risk_locations",
            "grid_shape",
            "data_status",
        }
        assert required_keys.issubset(result.keys()), (
            f"Missing keys: {required_keys - set(result.keys())}"
        )

    def test_pipeline_data_status_is_calculated(self):
        """Verify the data_status indicates CALCULATED, not synthetic/mock."""
        result = run_flood_pipeline(rainfall_mm_hr=45.0)
        assert "CALCULATED" in result["data_status"]
        # Synthetic GIS tag should also be present (transparency)
        assert "SYNTHETIC" in result["data_status"]

    def test_pipeline_uses_correct_curve_number(self):
        """Verify the default Sector V curve number (92.0) is applied."""
        result = run_flood_pipeline(rainfall_mm_hr=45.0)
        assert result["curve_number"] == 92.0

    def test_pipeline_custom_curve_number(self):
        """Verify that a custom curve number is used when provided."""
        result = run_flood_pipeline(rainfall_mm_hr=45.0, curve_number=80.0)
        assert result["curve_number"] == 80.0

    def test_pipeline_grid_shape(self):
        """Verify the simulation uses the 50×50 synthetic DEM grid."""
        result = run_flood_pipeline(rainfall_mm_hr=45.0)
        assert result["grid_shape"] == [50, 50]


class TestPipelineRainfallToRunoff:
    """Tests verifying that rainfall input correctly reaches the runoff calculation."""

    def test_rainfall_reaches_runoff(self):
        """A non-zero rainfall must produce a non-zero runoff_depth_mm."""
        result = run_flood_pipeline(rainfall_mm_hr=45.0, forecast_minutes=60)
        assert result["runoff_depth_mm"] > 0.0

    def test_higher_rainfall_produces_more_runoff(self):
        """Doubling rainfall should increase runoff."""
        result_low = run_flood_pipeline(rainfall_mm_hr=20.0, forecast_minutes=60)
        result_high = run_flood_pipeline(rainfall_mm_hr=60.0, forecast_minutes=60)
        assert result_high["runoff_depth_mm"] > result_low["runoff_depth_mm"]

    def test_longer_forecast_produces_more_runoff(self):
        """Longer forecast window = more total rainfall depth = more runoff."""
        result_short = run_flood_pipeline(rainfall_mm_hr=45.0, forecast_minutes=30)
        result_long = run_flood_pipeline(rainfall_mm_hr=45.0, forecast_minutes=120)
        assert result_long["runoff_depth_mm"] > result_short["runoff_depth_mm"]


class TestPipelineRunoffToSurface:
    """Tests verifying that runoff correctly reaches the surface accumulation model."""

    def test_runoff_produces_flood_depth(self):
        """Non-zero runoff must produce non-zero max_depth_cm."""
        result = run_flood_pipeline(rainfall_mm_hr=45.0, forecast_minutes=60)
        assert result["max_depth_cm"] > 0.0
        assert result["mean_depth_cm"] > 0.0

    def test_max_depth_gte_mean_depth(self):
        """Max depth must always be >= mean depth on a uniform grid."""
        result = run_flood_pipeline(rainfall_mm_hr=45.0, forecast_minutes=60)
        assert result["max_depth_cm"] >= result["mean_depth_cm"]

    def test_runoff_to_depth_conversion_consistency(self):
        """
        For a uniform grid with lumped CN, max == mean (all cells identical).
        Depth in cm should equal runoff_depth_mm / 10.
        The pipeline rounds runoff_depth_mm to 4 and depths to 2 decimal places,
        so we allow abs tolerance of 0.01 cm (the rounding granularity).
        """
        result = run_flood_pipeline(rainfall_mm_hr=45.0, forecast_minutes=60)
        # Uniform grid: runoff_mm → m = runoff_mm/1000 → cm = runoff_mm/10
        expected_depth_cm = result["runoff_depth_mm"] / 10.0
        assert pytest.approx(result["max_depth_cm"], abs=0.01) == expected_depth_cm
        assert pytest.approx(result["mean_depth_cm"], abs=0.01) == expected_depth_cm


class TestPipelineZeroRainfall:
    """Tests verifying that zero rainfall produces zero results throughout."""

    def test_zero_rainfall_produces_zero_runoff(self):
        result = run_flood_pipeline(rainfall_mm_hr=0.0, forecast_minutes=60)
        assert result["runoff_depth_mm"] == 0.0

    def test_zero_rainfall_produces_zero_depth(self):
        result = run_flood_pipeline(rainfall_mm_hr=0.0, forecast_minutes=60)
        assert result["max_depth_cm"] == 0.0
        assert result["mean_depth_cm"] == 0.0

    def test_zero_rainfall_produces_zero_risk_locations(self):
        result = run_flood_pipeline(rainfall_mm_hr=0.0, forecast_minutes=60)
        assert result["high_risk_locations"] == 0


class TestPipelineInvalidInputs:
    """Tests verifying that invalid inputs are properly rejected."""

    def test_negative_rainfall_rejected(self):
        with pytest.raises(ValueError, match="non-negative"):
            run_flood_pipeline(rainfall_mm_hr=-5.0)

    def test_zero_forecast_minutes_rejected(self):
        with pytest.raises(ValueError, match="positive"):
            run_flood_pipeline(rainfall_mm_hr=45.0, forecast_minutes=0)

    def test_negative_forecast_minutes_rejected(self):
        with pytest.raises(ValueError, match="positive"):
            run_flood_pipeline(rainfall_mm_hr=45.0, forecast_minutes=-30)

    def test_invalid_curve_number_rejected(self):
        with pytest.raises(ValidationError):
            run_flood_pipeline(rainfall_mm_hr=45.0, curve_number=0.0)

        with pytest.raises(ValidationError):
            run_flood_pipeline(rainfall_mm_hr=45.0, curve_number=105.0)


class TestPipelineRealisticScenarios:
    """Realistic monsoon scenarios for Salt Lake Sector V."""

    def test_light_rain_5mm_hr(self):
        """5 mm/hr for 60 min should produce minimal flooding."""
        result = run_flood_pipeline(rainfall_mm_hr=5.0, forecast_minutes=60)
        assert result["max_depth_cm"] < 5.0  # very shallow
        assert result["high_risk_locations"] == 0

    def test_heavy_monsoon_45mm_hr(self):
        """45 mm/hr for 60 min is a heavy shower — should produce measurable depth."""
        result = run_flood_pipeline(rainfall_mm_hr=45.0, forecast_minutes=60)
        assert result["runoff_depth_mm"] > 20.0  # CN=92, significant runoff
        assert result["max_depth_cm"] > 2.0

    def test_extreme_cloudburst_70mm_hr(self):
        """70 mm/hr extreme event should produce serious flooding."""
        result = run_flood_pipeline(rainfall_mm_hr=70.0, forecast_minutes=60)
        assert result["runoff_depth_mm"] > 40.0
        assert result["max_depth_cm"] > 4.0


# =========================================================================
# API Endpoint Integration Tests
# =========================================================================

class TestAPIFloodEndpoint:
    """Tests verifying the /api/flood/current endpoint returns calculated results."""

    def test_endpoint_returns_200(self):
        response = client.get("/api/flood/current")
        assert response.status_code == 200

    def test_endpoint_returns_calculated_data(self):
        """The endpoint should return CALCULATED data, not hardcoded mock."""
        response = client.get("/api/flood/current?rainfall_mm_hr=45.0&forecast_minutes=60")
        assert response.status_code == 200
        data = response.json()
        assert "CALCULATED" in data["data_status"]
        assert "runoff_depth_mm" in data
        assert "mean_depth_cm" in data

    def test_endpoint_all_required_fields(self):
        """Verify every required field is present in the API response."""
        response = client.get("/api/flood/current?rainfall_mm_hr=45.0")
        data = response.json()
        for key in [
            "timestamp", "rainfall_mm_hr", "runoff_depth_mm",
            "max_depth_cm", "mean_depth_cm", "high_risk_locations",
            "data_status",
        ]:
            assert key in data, f"Missing key: {key}"

    def test_endpoint_zero_rainfall(self):
        """Zero rainfall via the API should produce zero depth."""
        response = client.get("/api/flood/current?rainfall_mm_hr=0.0")
        assert response.status_code == 200
        data = response.json()
        assert data["runoff_depth_mm"] == 0.0
        assert data["max_depth_cm"] == 0.0
        assert data["mean_depth_cm"] == 0.0
        assert data["high_risk_locations"] == 0

    def test_endpoint_custom_forecast(self):
        """Verify custom forecast_minutes parameter is respected."""
        response = client.get(
            "/api/flood/current?rainfall_mm_hr=45.0&forecast_minutes=120"
        )
        assert response.status_code == 200
        data = response.json()
        assert data["forecast_minutes"] == 120

    def test_endpoint_negative_rainfall_rejected(self):
        """FastAPI Query validation should reject negative rainfall."""
        response = client.get("/api/flood/current?rainfall_mm_hr=-5.0")
        assert response.status_code == 422  # Validation error

    def test_endpoint_zero_forecast_rejected(self):
        """FastAPI Query validation should reject zero forecast_minutes."""
        response = client.get(
            "/api/flood/current?rainfall_mm_hr=45.0&forecast_minutes=0"
        )
        assert response.status_code == 422

    def test_endpoint_consistency_with_pipeline(self):
        """API result should match direct pipeline call (same inputs, same math)."""
        response = client.get(
            "/api/flood/current?rainfall_mm_hr=45.0&forecast_minutes=60"
        )
        data = response.json()

        direct = run_flood_pipeline(rainfall_mm_hr=45.0, forecast_minutes=60)

        # Numerical values should match exactly (same deterministic pipeline)
        assert data["rainfall_mm_hr"] == direct["rainfall_mm_hr"]
        assert data["runoff_depth_mm"] == direct["runoff_depth_mm"]
        assert data["max_depth_cm"] == direct["max_depth_cm"]
        assert data["mean_depth_cm"] == direct["mean_depth_cm"]
        assert data["high_risk_locations"] == direct["high_risk_locations"]


class TestAPIHealthEndpoint:
    """Verify existing health endpoints still work after changes."""

    def test_api_health(self):
        response = client.get("/api/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"

    def test_root_health(self):
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
