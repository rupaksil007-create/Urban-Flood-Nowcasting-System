"""
Unit tests for Time-Based Flood Nowcasting Simulation Engine (src/flood/engine.py).
"""

import pytest
from src.flood.engine import NowcastSimulationEngine
from src.gis.provider import SyntheticGISProvider


class TestNowcastSimulationEngine:
    """Tests for multi-timestep simulation engine."""

    @pytest.fixture
    def engine(self):
        # 10x10 small synthetic grid for fast tests
        provider = SyntheticGISProvider(n_rows=10, n_cols=10)
        return NowcastSimulationEngine(gis_provider=provider)

    def test_run_nowcast_constant_rainfall(self, engine):
        result = engine.run_nowcast(
            default_rainfall_mm_hr=45.0,
            forecast_minutes=60,
            timestep_minutes=15,
        )

        assert "simulation_id" in result
        assert result["forecast_minutes"] == 60
        assert result["timestep_minutes"] == 15
        assert len(result["timeline"]) == 5  # T+0, T+15, T+30, T+45, T+60

        # Verify timeline timestamps are ordered
        mins = [t["forecast_minute"] for t in result["timeline"]]
        assert mins == [0, 15, 30, 45, 60]

        # Statistics checks
        stats = result["statistics"]
        assert stats["max_flood_depth_cm"] >= 0.0
        assert stats["total_rainfall_mm"] == 45.0  # 45 mm/hr for 1 hr = 45 mm
        assert stats["total_runoff_mm"] > 0.0

    def test_run_nowcast_variable_timeseries(self, engine):
        # 4 steps of 15 min = 60 min total
        rain_series = [35.0, 50.0, 60.0, 20.0]
        result = engine.run_nowcast(
            rainfall_forecast=rain_series,
            forecast_minutes=60,
            timestep_minutes=15,
        )

        assert len(result["timeline"]) == 5
        # Verify rainfall rates match
        assert result["timeline"][1]["rainfall_mm_hr"] == 35.0
        assert result["timeline"][2]["rainfall_mm_hr"] == 50.0
        assert result["timeline"][3]["rainfall_mm_hr"] == 60.0
        assert result["timeline"][4]["rainfall_mm_hr"] == 20.0

    def test_zero_rainfall_simulation(self, engine):
        result = engine.run_nowcast(
            default_rainfall_mm_hr=0.0,
            forecast_minutes=60,
            timestep_minutes=15,
        )

        assert result["statistics"]["max_flood_depth_cm"] == 0.0
        assert result["statistics"]["total_rainfall_mm"] == 0.0
        assert result["statistics"]["total_runoff_mm"] == 0.0
        assert result["risk_summary"]["SAFE"] == 100

    def test_invalid_forecast_or_timestep(self, engine):
        with pytest.raises(ValueError, match="forecast_minutes must be strictly positive"):
            engine.run_nowcast(forecast_minutes=0)

        with pytest.raises(ValueError, match="timestep_minutes must be strictly positive"):
            engine.run_nowcast(timestep_minutes=-10)

        with pytest.raises(ValueError, match="timestep_minutes cannot exceed forecast_minutes"):
            engine.run_nowcast(forecast_minutes=30, timestep_minutes=60)

    def test_negative_rainfall_rejection(self, engine):
        with pytest.raises(ValueError, match="rainfall"):
            engine.run_nowcast(default_rainfall_mm_hr=-10.0)

        with pytest.raises(ValueError, match="rainfall"):
            engine.run_nowcast(rainfall_forecast=[10.0, -5.0, 20.0])
