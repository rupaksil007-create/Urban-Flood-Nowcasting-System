"""
Time-Based Flood Nowcasting Simulation Engine with 1D/2D Drainage Coupling.

Orchestrates the multi-timestep urban flood nowcasting pipeline:
  1. Rainfall forecast time-series ingestion (0–3 hour horizon).
  2. Spatially distributed or lumped SCS-CN runoff computation.
  3. 2D DEM-based overland flow routing across terrain.
  4. 1D stormwater drainage graph intake, conveyance, bottleneck detection, and surcharge.
  5. Surcharge back-propagation onto street surface.
  6. Temporal tracking of water depth, risk classification, and high-risk zones.
"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import List, Optional, Dict, Any

import numpy as np

from src.config.settings import settings
from src.gis.provider import GISDataProvider, get_gis_provider
from src.hydrology.runoff import calculate_scs_runoff
from src.flood.coupling import SurfaceDrainageCoupler
from src.flood.risk import get_risk_summary


class NowcastSimulationEngine:
    """
    Simulation engine running coupled 2D overland flow and 1D pipe drainage nowcasts.
    """

    def __init__(self, gis_provider: Optional[GISDataProvider] = None):
        """
        Initializes the nowcast engine with a GIS provider.
        """
        self.gis_provider = gis_provider or get_gis_provider()
        self.dem = self.gis_provider.get_dem()
        self.cn_grid = self.gis_provider.get_curve_number_grid()
        self.study_area = self.gis_provider.get_study_area()
        self.drainage_network = self.gis_provider.get_drainage_network()

    def run_nowcast(
        self,
        rainfall_forecast: Optional[List[float]] = None,
        default_rainfall_mm_hr: float = 45.0,
        forecast_minutes: int = 180,
        timestep_minutes: int = 15,
        curve_number: Optional[float] = None,
    ) -> Dict[str, Any]:
        """
        Runs a full time-stepped coupled nowcasting simulation.

        Args:
            rainfall_forecast: List of rainfall rates (mm/hr) for each timestep.
                If None, constant default_rainfall_mm_hr is applied.
            default_rainfall_mm_hr: Fallback constant rainfall intensity (mm/hr).
            forecast_minutes: Total forecast window duration in minutes (e.g. 180).
            timestep_minutes: Interval between forecast steps in minutes (e.g. 15).
            curve_number: Optional Curve Number override (uses spatial CN grid if None).

        Returns:
            Dictionary containing simulation timeline, statistics, risk summaries,
            overloaded drainage nodes, and surcharge locations.
        """
        if forecast_minutes <= 0:
            raise ValueError("forecast_minutes must be strictly positive")
        if timestep_minutes <= 0:
            raise ValueError("timestep_minutes must be strictly positive")
        if timestep_minutes > forecast_minutes:
            raise ValueError("timestep_minutes cannot exceed forecast_minutes")

        num_steps = max(1, forecast_minutes // timestep_minutes)

        # Prepare rainfall rate for each step
        if rainfall_forecast is not None and len(rainfall_forecast) > 0:
            if any(r < 0.0 for r in rainfall_forecast):
                raise ValueError("rainfall values cannot be negative")
            rates = list(rainfall_forecast)
            while len(rates) < num_steps:
                rates.append(rates[-1])
            step_rainfall_rates = rates[:num_steps]
        else:
            if default_rainfall_mm_hr < 0.0:
                raise ValueError("rainfall intensity must be non-negative")
            step_rainfall_rates = [default_rainfall_mm_hr] * num_steps

        # Initialize Coupled 1D/2D Engine
        timestep_seconds = timestep_minutes * 60.0
        from src.drainage.network import build_drainage_network_from_gis
        routing_net = build_drainage_network_from_gis(self.drainage_network, self.dem)
        coupler = SurfaceDrainageCoupler(
            dem=self.dem,
            drainage_network=routing_net,
            timestep_seconds=timestep_seconds,
        )

        n_rows, n_cols = self.dem.n_rows, self.dem.n_cols
        cn_array = (
            np.full((n_rows, n_cols), curve_number, dtype=np.float64)
            if curve_number is not None
            else self.cn_grid.cn_array
        )

        timeline_records = []
        simulation_id = f"sim_{uuid.uuid4().hex[:10]}"
        sim_timestamp = datetime.now(timezone.utc).isoformat()

        total_rainfall_depth_mm = 0.0
        total_runoff_depth_mm = 0.0
        peak_max_depth_cm = 0.0
        peak_risk_minute = 0
        all_surcharge_locations = []
        all_overloaded_nodes = []

        # Record initial state at T+0
        init_summary = get_risk_summary(coupler.current_depth_cm)
        timeline_records.append(
            {
                "forecast_minute": 0,
                "rainfall_mm_hr": round(float(step_rainfall_rates[0]), 2),
                "runoff_depth_mm": 0.0,
                "max_depth_cm": 0.0,
                "mean_depth_cm": 0.0,
                "flooded_cell_count": 0,
                "high_risk_count": 0,
                "risk_counts": init_summary,
                "drainage_summary": {
                    "total_inflow_m3_s": 0.0,
                    "total_conveyed_m3_s": 0.0,
                    "total_surcharge_m3_s": 0.0,
                    "overloaded_nodes_count": 0,
                    "overloaded_edges_count": 0,
                },
                "depth_grid": coupler.current_depth_cm.round(1).tolist(),
            }
        )

        # Advance step by step
        for step_idx in range(num_steps):
            rain_rate = step_rainfall_rates[step_idx]
            rain_depth_step = rain_rate * (timestep_minutes / 60.0)
            total_rainfall_depth_mm += rain_depth_step

            # SCS-CN Runoff
            mean_cn = float(np.mean(cn_array))
            runoff_res = calculate_scs_runoff(rain_depth_step, mean_cn)
            total_runoff_depth_mm += runoff_res.runoff_mm

            step_runoff_grid = np.full((n_rows, n_cols), runoff_res.runoff_mm, dtype=np.float64)
            
            # Step the coupled 1D-2D system
            updated_depth_m, drainage_res = coupler.step(step_runoff_grid)

            depth_cm = coupler.current_depth_cm
            max_d = coupler.max_depth_cm
            mean_d = coupler.mean_depth_cm
            step_risk = get_risk_summary(depth_cm)
            flooded_cells = int(np.sum(depth_cm > settings.risk_threshold_safe_cm))
            high_risk_cells = int(step_risk["HIGH"] + step_risk["SEVERE"])

            if max_d > peak_max_depth_cm:
                peak_max_depth_cm = max_d
                peak_risk_minute = (step_idx + 1) * timestep_minutes

            # Track overloaded nodes and surcharge
            for onode in drainage_res.get("overloaded_nodes", []):
                if onode["node_id"] not in [x["node_id"] for x in all_overloaded_nodes]:
                    all_overloaded_nodes.append(onode)
                if onode["surcharge_m3_s"] > 0:
                    surch_item = {
                        "node_id": onode["node_id"],
                        "minute": (step_idx + 1) * timestep_minutes,
                        "surcharge_m3_s": onode["surcharge_m3_s"],
                        "surcharge_volume_m3": round(onode["surcharge_m3_s"] * timestep_seconds, 2),
                        "coordinates": onode["coordinates"],
                        "grid_pos": onode["grid_pos"],
                    }
                    all_surcharge_locations.append(surch_item)

            timeline_records.append(
                {
                    "forecast_minute": (step_idx + 1) * timestep_minutes,
                    "rainfall_mm_hr": round(float(rain_rate), 2),
                    "runoff_depth_mm": round(float(runoff_res.runoff_mm), 3),
                    "max_depth_cm": round(float(max_d), 2),
                    "mean_depth_cm": round(float(mean_d), 2),
                    "flooded_cell_count": flooded_cells,
                    "high_risk_count": high_risk_cells,
                    "risk_counts": step_risk,
                    "drainage_summary": drainage_res,
                    "depth_grid": depth_cm.round(1).tolist(),
                }
            )

        final_risk = timeline_records[-1]["risk_counts"]

        return {
            "simulation_id": simulation_id,
            "timestamp": sim_timestamp,
            "forecast_minutes": forecast_minutes,
            "timestep_minutes": timestep_minutes,
            "timeline": timeline_records,
            "statistics": {
                "max_flood_depth_cm": round(peak_max_depth_cm, 2),
                "mean_flood_depth_cm": round(timeline_records[-1]["mean_depth_cm"], 2),
                "flooded_cell_count": timeline_records[-1]["flooded_cell_count"],
                "high_risk_count": timeline_records[-1]["high_risk_count"],
                "peak_risk_minute": peak_risk_minute,
                "total_rainfall_mm": round(total_rainfall_depth_mm, 2),
                "total_runoff_mm": round(total_runoff_depth_mm, 2),
            },
            "risk_summary": final_risk,
            "overloaded_drainage_nodes": all_overloaded_nodes,
            "surcharge_locations": all_surcharge_locations,
            "bounds": {
                "min_lat": self.study_area.min_lat,
                "max_lat": self.study_area.max_lat,
                "min_lon": self.study_area.min_lon,
                "max_lon": self.study_area.max_lon,
                "study_area_name": self.study_area.name,
            },
            "grid_shape": [n_rows, n_cols],
            "data_status": f"1D/2D COUPLED ROUTING ({self.dem.data_source})",
        }
