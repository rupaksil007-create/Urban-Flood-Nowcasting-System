"""
Synthetic GIS Data Generators for the Urban Flood Nowcasting System.

Generates clearly-labelled SYNTHETIC DEM, drainage, and road data for
Salt Lake Sector V, Kolkata so that development and testing can proceed
while the GIS teammate prepares real datasets.

EVERY synthetic dataset is tagged:
  "SYNTHETIC DEMO DATA — NOT REAL GIS DATA"
"""

from __future__ import annotations

import numpy as np
from src.gis.models import (
    StudyArea,
    DEMGrid,
    DrainageNode,
    DrainageEdge,
    DrainageNetwork,
    RoadSegment,
    RoadNetwork,
)

# Shared provenance tag
_SYNTHETIC_TAG = "SYNTHETIC DEMO DATA — NOT REAL GIS DATA"


# ---------------------------------------------------------------------------
# Study Area (Salt Lake Sector V, Kolkata)
# ---------------------------------------------------------------------------

def synthetic_study_area() -> StudyArea:
    """
    Returns the canonical Salt Lake Sector V study area definition.
    Bounding box matches src/config/settings.py.
    """
    return StudyArea(
        name="Salt Lake Sector V, Kolkata",
        crs="EPSG:4326",
        min_lat=22.5650,
        max_lat=22.5850,
        min_lon=88.4200,
        max_lon=88.4450,
    )


# ---------------------------------------------------------------------------
# Digital Elevation Model
# ---------------------------------------------------------------------------

def synthetic_dem(n_rows: int = 50, n_cols: int = 50, seed: int = 42) -> DEMGrid:
    """
    Generates a synthetic DEM grid for Salt Lake Sector V.

    The generated elevations mimic a flat, low-lying urban plain (typical of
    eastern Kolkata) with:
      - Base elevation ≈ 4.5 m above MSL (realistic for this area).
      - A gentle NW→SE gradient (≈ 0.5 m total drop over ~2 km).
      - Small-scale random micro-topography (± 0.3 m) representing roads,
        pavements, and building footprints.

    Args:
        n_rows: Number of grid rows (default 50).
        n_cols: Number of grid columns (default 50).
        seed:   Random seed for reproducibility (default 42).

    Returns:
        DEMGrid with elevation_values, metadata, and provenance tag.
    """
    rng = np.random.default_rng(seed)

    # Study area is ~2 km N-S × 2.5 km E-W
    # Cell size ≈ study-area extent / grid size  (for a 50×50 grid ≈ 40–50 m)
    study = synthetic_study_area()
    ns_extent_m = (study.max_lat - study.min_lat) * 111_320.0  # ≈ 2 226 m
    ew_extent_m = (study.max_lon - study.min_lon) * 111_320.0 * np.cos(np.radians(22.575))
    cell_size_m = round(max(ns_extent_m / n_rows, ew_extent_m / n_cols), 2)

    # 1. Base elevation (metres above MSL)
    base = 4.5

    # 2. NW→SE gradient: higher in NW corner, lower in SE corner
    row_grad = np.linspace(0.0, -0.3, n_rows).reshape(-1, 1)   # north → south drop
    col_grad = np.linspace(0.0, -0.2, n_cols).reshape(1, -1)   # west → east drop
    gradient = row_grad + col_grad  # combined tilt

    # 3. Micro-topography (small bumps / depressions)
    noise = rng.normal(loc=0.0, scale=0.15, size=(n_rows, n_cols))

    # 4. A synthetic depression (low spot) near the centre to represent a
    #    waterlogging-prone area (e.g. CK Market underpass analogue)
    centre_r, centre_c = n_rows // 2, n_cols // 2
    rr, cc = np.meshgrid(
        np.arange(n_rows) - centre_r,
        np.arange(n_cols) - centre_c,
        indexing="ij",
    )
    depression = -0.4 * np.exp(-(rr**2 + cc**2) / (2 * (n_rows * 0.12) ** 2))

    elevation = base + gradient + noise + depression

    # Ensure no negative elevations (unrealistic for this area)
    elevation = np.clip(elevation, 2.0, 8.0)

    return DEMGrid(
        study_area=study,
        n_rows=n_rows,
        n_cols=n_cols,
        cell_size_m=cell_size_m,
        elevation_values=elevation.tolist(),
        data_source=_SYNTHETIC_TAG,
    )


# ---------------------------------------------------------------------------
# Drainage Network
# ---------------------------------------------------------------------------

def synthetic_drainage(seed: int = 42) -> DrainageNetwork:
    """
    Generates a small synthetic drainage network for Salt Lake Sector V.

    The network is a directed graph with 8 nodes and 7 edges forming a
    tree that flows generally northward toward the Kestopur Canal outfall.

    Returns:
        DrainageNetwork with nodes, edges, and provenance tag.
    """
    study = synthetic_study_area()

    nodes = [
        DrainageNode(
            node_id="DN-01", latitude=22.5680, longitude=88.4220,
            elevation_m=4.3, capacity_m3_s=0.8,
        ),
        DrainageNode(
            node_id="DN-02", latitude=22.5700, longitude=88.4280,
            elevation_m=4.2, capacity_m3_s=1.0,
        ),
        DrainageNode(
            node_id="DN-03", latitude=22.5720, longitude=88.4330,
            elevation_m=4.1, capacity_m3_s=1.2,
        ),
        DrainageNode(
            node_id="DN-04", latitude=22.5740, longitude=88.4260,
            elevation_m=4.0, capacity_m3_s=1.5,
        ),
        DrainageNode(
            node_id="DN-05", latitude=22.5760, longitude=88.4310,
            elevation_m=3.9, capacity_m3_s=1.8,
        ),
        DrainageNode(
            node_id="DN-06", latitude=22.5780, longitude=88.4360,
            elevation_m=3.8, capacity_m3_s=2.0,
        ),
        DrainageNode(
            node_id="DN-07", latitude=22.5810, longitude=88.4320,
            elevation_m=3.6, capacity_m3_s=2.5,
        ),
        # Outfall at Kestopur Canal
        DrainageNode(
            node_id="DN-OUT", latitude=22.5835, longitude=88.4350,
            elevation_m=3.2, capacity_m3_s=5.0,
        ),
    ]

    edges = [
        DrainageEdge(
            edge_id="DE-01", from_node="DN-01", to_node="DN-02",
            length_m=720.0, diameter_m=0.60, capacity_m3_s=0.8,
        ),
        DrainageEdge(
            edge_id="DE-02", from_node="DN-02", to_node="DN-04",
            length_m=480.0, diameter_m=0.60, capacity_m3_s=1.0,
        ),
        DrainageEdge(
            edge_id="DE-03", from_node="DN-03", to_node="DN-05",
            length_m=520.0, diameter_m=0.75, capacity_m3_s=1.2,
        ),
        DrainageEdge(
            edge_id="DE-04", from_node="DN-04", to_node="DN-05",
            length_m=560.0, diameter_m=0.75, capacity_m3_s=1.5,
        ),
        DrainageEdge(
            edge_id="DE-05", from_node="DN-05", to_node="DN-07",
            length_m=600.0, diameter_m=0.90, capacity_m3_s=1.8,
        ),
        DrainageEdge(
            edge_id="DE-06", from_node="DN-06", to_node="DN-07",
            length_m=400.0, diameter_m=0.90, capacity_m3_s=2.0,
        ),
        DrainageEdge(
            edge_id="DE-07", from_node="DN-07", to_node="DN-OUT",
            length_m=320.0, diameter_m=1.20, capacity_m3_s=2.5,
        ),
    ]

    return DrainageNetwork(
        study_area=study,
        nodes=nodes,
        edges=edges,
        data_source=_SYNTHETIC_TAG,
    )


# ---------------------------------------------------------------------------
# Road Network
# ---------------------------------------------------------------------------

def synthetic_roads() -> RoadNetwork:
    """
    Generates synthetic road segments for Salt Lake Sector V.

    Returns:
        RoadNetwork with segments and provenance tag.
    """
    study = synthetic_study_area()

    segments = [
        RoadSegment(
            road_id="RD-01",
            start_lat=22.5660, start_lon=88.4210,
            end_lat=22.5840, end_lon=88.4210,
            road_name="Broadway (N-S, West)",
            length_m=2000.0,
        ),
        RoadSegment(
            road_id="RD-02",
            start_lat=22.5660, start_lon=88.4350,
            end_lat=22.5840, end_lon=88.4350,
            road_name="Major Arterial Road (N-S, East)",
            length_m=2000.0,
        ),
        RoadSegment(
            road_id="RD-03",
            start_lat=22.5700, start_lon=88.4200,
            end_lat=22.5700, end_lon=88.4450,
            road_name="EP Block Connector (E-W, South)",
            length_m=2500.0,
        ),
        RoadSegment(
            road_id="RD-04",
            start_lat=22.5780, start_lon=88.4200,
            end_lat=22.5780, end_lon=88.4450,
            road_name="Sector V Main Road (E-W, North)",
            length_m=2500.0,
        ),
        RoadSegment(
            road_id="RD-05",
            start_lat=22.5720, start_lon=88.4280,
            end_lat=22.5760, end_lon=88.4380,
            road_name="Module Connector Diagonal",
            length_m=1200.0,
        ),
        RoadSegment(
            road_id="RD-06",
            start_lat=22.5750, start_lon=88.4250,
            end_lat=22.5750, end_lon=88.4400,
            road_name="Webel More to SDF Road",
            length_m=1600.0,
        ),
    ]

    return RoadNetwork(
        study_area=study,
        segments=segments,
        data_source=_SYNTHETIC_TAG,
    )


# ---------------------------------------------------------------------------
# Curve Number Grid (LULC proxy)
# ---------------------------------------------------------------------------

def synthetic_cn_grid(
    n_rows: int = 50,
    n_cols: int = 50,
    base_cn: float = 92.0,
    seed: int = 42,
) -> "CurveNumberGrid":
    """
    Generates a synthetic SCS Curve Number grid for Salt Lake Sector V.
    Values simulate urban commercial/paved areas (CN ~90-95) with small open/vegetated
    patches (CN ~80-86).
    """
    from src.gis.models import CurveNumberGrid

    rng = np.random.default_rng(seed)
    study = synthetic_study_area()
    dem = synthetic_dem(n_rows=n_rows, n_cols=n_cols, seed=seed)

    # Base variation around high urban CN (commercial district)
    cn_arr = rng.normal(loc=base_cn, scale=2.5, size=(n_rows, n_cols))
    
    # Introduce small park / open green space in south-east
    cn_arr[n_rows - 10 : n_rows - 2, n_cols - 10 : n_cols - 2] = rng.normal(
        loc=82.0, scale=1.5, size=(8, 8)
    )
    
    # Main arterial roads (high imperviousness CN 98)
    cn_arr[n_rows // 2, :] = 98.0
    cn_arr[:, n_cols // 2] = 98.0

    # Clip to valid range [50, 99]
    cn_arr = np.clip(cn_arr, 50.0, 99.0)

    return CurveNumberGrid(
        study_area=study,
        n_rows=n_rows,
        n_cols=n_cols,
        cell_size_m=dem.cell_size_m,
        cn_values=cn_arr.tolist(),
        data_source=_SYNTHETIC_TAG,
    )

