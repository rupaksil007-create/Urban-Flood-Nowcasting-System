from pydantic import BaseModel, Field
from typing import List, Optional, Dict, Any
from fastapi import APIRouter, Query, Body
from fastapi.responses import JSONResponse
import numpy as np

from src.flood.pipeline import run_flood_pipeline
from src.flood.engine import NowcastSimulationEngine
from src.gis.provider import get_gis_provider

router = APIRouter()


class FloodSimulationRequest(BaseModel):
    """Request payload for multi-timestep flood nowcasting simulation."""
    rainfall_forecast: Optional[List[float]] = Field(
        default=None,
        description="Optional list of rainfall intensities (mm/hr) per timestep"
    )
    rainfall_mm_hr: Optional[float] = Field(
        default=45.0,
        ge=0.0,
        description="Fallback constant rainfall intensity in mm/hr"
    )
    forecast_minutes: int = Field(
        default=180,
        gt=0,
        le=360,
        description="Forecast duration in minutes (default 180 = 3h)"
    )
    timestep_minutes: int = Field(
        default=15,
        gt=0,
        le=60,
        description="Simulation timestep interval in minutes (default 15m)"
    )
    curve_number: Optional[float] = Field(
        default=None,
        gt=0.0,
        le=100.0,
        description="Optional SCS Curve Number override"
    )


@router.get("/health")
def api_health():
    """
    Health check endpoint under the /api prefix.
    """
    return {
        "status": "healthy",
        "hydrology_configured": True,
        "drainage_configured": True,
        "flood_model_configured": True,
        "routing_configured": True
    }


@router.get("/flood/current")
def get_current_flood(
    rainfall_mm_hr: float = Query(
        default=45.0,
        ge=0.0,
        description="Rainfall intensity in mm/hr (must be >= 0)",
    ),
    forecast_minutes: int = Query(
        default=60,
        gt=0,
        description="Forecast duration in minutes (must be > 0)",
    ),
):
    """
    Runs the real rainfall → runoff → surface-water-accumulation pipeline
    and returns calculated flood statistics.

    Query Parameters:
        rainfall_mm_hr:   Rainfall intensity in mm/hr (default 45.0).
        forecast_minutes: Forecast window in minutes (default 60).

    Returns:
        JSON with: timestamp, rainfall_mm_hr, forecast_minutes, curve_number,
        runoff_depth_mm, max_depth_cm, mean_depth_cm, high_risk_locations,
        grid_shape, data_status.
    """
    try:
        result = run_flood_pipeline(
            rainfall_mm_hr=rainfall_mm_hr,
            forecast_minutes=forecast_minutes,
        )
        return result
    except (ValueError, Exception) as exc:
        return JSONResponse(
            status_code=400,
            content={"error": str(exc)},
        )


@router.post("/flood/simulate")
def post_simulate_flood(payload: FloodSimulationRequest = Body(...)):
    """
    Executes a multi-timestep 2D DEM-based overland flow routing simulation
    over a 0–3 hour forecast horizon.
    """
    try:
        engine = NowcastSimulationEngine(gis_provider=get_gis_provider())
        result = engine.run_nowcast(
            rainfall_forecast=payload.rainfall_forecast,
            default_rainfall_mm_hr=payload.rainfall_mm_hr or 45.0,
            forecast_minutes=payload.forecast_minutes,
            timestep_minutes=payload.timestep_minutes,
            curve_number=payload.curve_number,
        )
        return result
    except (ValueError, Exception) as exc:
        return JSONResponse(
            status_code=400,
            content={"error": str(exc)},
        )


@router.get("/gis/info")
def get_gis_info():
    """
    Returns spatial reference system (CRS), bounds, resolution, and data sources.
    """
    try:
        from src.gis.provider import gis_status, gis_fallback_reason
        provider = get_gis_provider()
        dem = provider.get_dem()
        study = provider.get_study_area()
        available_layers = ["dem", "landcover", "roads", "buildings", "drainage"]
        return {
            "crs": study.crs,
            "bounds": {
                "min_lat": study.min_lat,
                "max_lat": study.max_lat,
                "min_lon": study.min_lon,
                "max_lon": study.max_lon,
            },
            "dem_resolution_m": dem.cell_size_m,
            "dem_shape": [dem.n_rows, dem.n_cols],
            "data_sources": {
                "dem": dem.data_source,
                "curve_number": provider.get_curve_number_grid().data_source,
                "roads": provider.get_road_network().data_source,
                "drainage": provider.get_drainage_network().data_source,
            },
            "available_layers": available_layers,
            "gis_status": gis_status,
            "gis_fallback_reason": gis_fallback_reason,
        }
    except Exception as exc:
        return JSONResponse(
            status_code=400,
            content={"error": str(exc)},
        )


@router.get("/gis/dem")
def get_gis_dem():
    """
    Returns the DEM elevation grid array and statistical elevation metrics.
    """
    try:
        provider = get_gis_provider()
        dem = provider.get_dem()
        elev_arr = np.array(dem.elevation_values, dtype=float)
        return {
            "n_rows": dem.n_rows,
            "n_cols": dem.n_cols,
            "cell_size_m": round(float(dem.cell_size_m), 2),
            "min_elevation_m": round(float(np.nanmin(elev_arr)), 2),
            "max_elevation_m": round(float(np.nanmax(elev_arr)), 2),
            "mean_elevation_m": round(float(np.nanmean(elev_arr)), 2),
            "elevation_grid": dem.elevation_values,
            "bounds": {
                "min_lat": dem.study_area.min_lat,
                "max_lat": dem.study_area.max_lat,
                "min_lon": dem.study_area.min_lon,
                "max_lon": dem.study_area.max_lon,
            },
            "crs": dem.study_area.crs,
            "data_source": dem.data_source,
        }
    except Exception as exc:
        return JSONResponse(
            status_code=400,
            content={"error": str(exc)},
        )


@router.get("/gis/roads")
def get_gis_roads():
    """
    Returns the road network as a GeoJSON FeatureCollection.
    """
    try:
        provider = get_gis_provider()
        roads = provider.get_road_network()
        features = []
        for seg in roads.segments:
            features.append({
                "type": "Feature",
                "properties": {
                    "id": seg.road_id,
                    "name": seg.road_name,
                    "length_m": seg.length_m,
                },
                "geometry": {
                    "type": "LineString",
                    "coordinates": [
                        [seg.start_lon, seg.start_lat],
                        [seg.end_lon, seg.end_lat]
                    ]
                }
            })
        return {
            "type": "FeatureCollection",
            "features": features,
            "data_source": roads.data_source
        }
    except Exception as exc:
        return JSONResponse(
            status_code=400,
            content={"error": str(exc)},
        )


@router.get("/gis/drainage")
def get_gis_drainage():
    """
    Returns the drainage network pipes and nodes as a GeoJSON FeatureCollection.
    """
    try:
        provider = get_gis_provider()
        drainage = provider.get_drainage_network()
        features = []
        node_coords = {n.node_id: (n.longitude, n.latitude) for n in drainage.nodes}
        for edge in drainage.edges:
            start_coord = node_coords.get(edge.from_node)
            end_coord = node_coords.get(edge.to_node)
            if start_coord and end_coord:
                features.append({
                    "type": "Feature",
                    "properties": {
                        "id": edge.edge_id,
                        "type": "conduit",
                        "from_node": edge.from_node,
                        "to_node": edge.to_node,
                        "diameter_m": edge.diameter_m,
                        "length_m": edge.length_m,
                        "capacity_m3_s": edge.capacity_m3_s,
                    },
                    "geometry": {
                        "type": "LineString",
                        "coordinates": [start_coord, end_coord]
                    }
                })
        for node in drainage.nodes:
            features.append({
                "type": "Feature",
                "properties": {
                    "id": node.node_id,
                    "type": "node",
                    "elevation_m": node.elevation_m,
                    "capacity_m3_s": node.capacity_m3_s,
                },
                "geometry": {
                    "type": "Point",
                    "coordinates": [node.longitude, node.latitude]
                }
            })
        return {
            "type": "FeatureCollection",
            "features": features,
            "data_source": drainage.data_source
        }
    except Exception as exc:
        return JSONResponse(
            status_code=400,
            content={"error": str(exc)},
        )


@router.get("/hydraulics/summary")
def get_hydraulics_summary(
    rainfall_mm_hr: float = Query(
        default=45.0,
        ge=0.0,
        description="Rainfall intensity in mm/hr",
    ),
    forecast_minutes: int = Query(
        default=60,
        gt=0,
        description="Forecast duration in minutes",
    ),
):
    """
    Returns hydraulic performance metrics and drainage stress indicators
    calculated by the coupled 1D/2D simulation engine.
    """
    try:
        provider = get_gis_provider()
        engine = NowcastSimulationEngine(gis_provider=provider)
        result = engine.run_nowcast(
            default_rainfall_mm_hr=rainfall_mm_hr,
            forecast_minutes=forecast_minutes,
            timestep_minutes=15,
        )
        
        latest_step = result["timeline"][-1] if result.get("timeline") else {}
        drainage_sum = latest_step.get("drainage_summary", {})
        
        gis_drainage = provider.get_drainage_network()
        total_pipe_cap = sum(e.capacity_m3_s for e in gis_drainage.edges)
        total_node_cap = sum(n.capacity_m3_s for n in gis_drainage.nodes)

        return {
            "timestamp": result.get("timestamp"),
            "rainfall_mm_hr": rainfall_mm_hr,
            "forecast_minutes": forecast_minutes,
            "total_inflow_m3_s": drainage_sum.get("total_inflow_m3_s", 0.0),
            "total_conveyed_m3_s": drainage_sum.get("total_conveyed_m3_s", 0.0),
            "total_surcharge_m3_s": drainage_sum.get("total_surcharge_m3_s", 0.0),
            "total_outfall_discharge_m3_s": drainage_sum.get("total_outfall_discharge_m3_s", 0.0),
            "overloaded_nodes_count": drainage_sum.get("overloaded_nodes_count", 0),
            "overloaded_edges_count": drainage_sum.get("overloaded_edges_count", 0),
            "overloaded_nodes": result.get("overloaded_drainage_nodes", []),
            "surcharge_locations": result.get("surcharge_locations", []),
            "overloaded_edges": drainage_sum.get("overloaded_edges", []),
            "total_pipe_capacity_m3_s": round(total_pipe_cap, 2),
            "total_node_capacity_m3_s": round(total_node_cap, 2),
            "total_pipes": len(gis_drainage.edges),
            "total_nodes": len(gis_drainage.nodes),
            "data_source": gis_drainage.data_source,
        }
    except Exception as exc:
        return JSONResponse(
            status_code=400,
            content={"error": str(exc)},
        )


