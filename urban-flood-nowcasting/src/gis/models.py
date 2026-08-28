"""
GIS Data Models for the Urban Flood Nowcasting System.

Defines Pydantic schemas for study areas, DEM grids, drainage networks,
and road segments.  These models serve as the canonical data contract
between the GIS data layer and all downstream consumers (flood engine,
dashboard API, visualisation).
"""

from __future__ import annotations
from typing import List, Optional
from pydantic import BaseModel, Field, field_validator
import numpy as np


# ---------------------------------------------------------------------------
# Study Area
# ---------------------------------------------------------------------------

class StudyArea(BaseModel):
    """Geographic bounding box and CRS metadata for the study region."""

    name: str = Field(..., description="Human-readable study area name")
    crs: str = Field(
        default="EPSG:4326",
        description="Coordinate Reference System (e.g. EPSG:4326 for WGS 84)",
    )
    min_lat: float = Field(..., ge=-90.0, le=90.0)
    max_lat: float = Field(..., ge=-90.0, le=90.0)
    min_lon: float = Field(..., ge=-180.0, le=180.0)
    max_lon: float = Field(..., ge=-180.0, le=180.0)

    @field_validator("max_lat")
    @classmethod
    def lat_order(cls, v, info):
        min_lat = info.data.get("min_lat")
        if min_lat is not None and v <= min_lat:
            raise ValueError("max_lat must be greater than min_lat")
        return v

    @field_validator("max_lon")
    @classmethod
    def lon_order(cls, v, info):
        min_lon = info.data.get("min_lon")
        if min_lon is not None and v <= min_lon:
            raise ValueError("max_lon must be greater than min_lon")
        return v


# ---------------------------------------------------------------------------
# DEM Grid
# ---------------------------------------------------------------------------

class DEMGrid(BaseModel):
    """
    Digital Elevation Model represented as a 2D NumPy array with geospatial
    metadata.

    The ``elevation_m`` field holds a 2D grid (rows × cols) of ground-surface
    elevations in metres above mean sea level.

    NOTE:
      NumPy arrays are not natively supported by Pydantic v2.  We store the
      array as ``list[list[float]]`` internally and expose helper properties
      for NumPy access.
    """

    study_area: StudyArea
    n_rows: int = Field(..., gt=0, description="Number of rows in the DEM grid")
    n_cols: int = Field(..., gt=0, description="Number of columns in the DEM grid")
    cell_size_m: float = Field(
        ..., gt=0.0, description="Side length of each square grid cell in metres"
    )
    elevation_values: List[List[float]] = Field(
        ..., description="2D list of elevation values in metres (row-major)"
    )
    data_source: str = Field(
        default="UNKNOWN",
        description="Provenance tag — e.g. 'SYNTHETIC DEMO DATA' or 'SRTM 30 m'",
    )

    @field_validator("elevation_values")
    @classmethod
    def check_dimensions(cls, v, info):
        n_rows = info.data.get("n_rows")
        n_cols = info.data.get("n_cols")
        if n_rows is not None and len(v) != n_rows:
            raise ValueError(
                f"elevation_values has {len(v)} rows, expected {n_rows}"
            )
        if n_cols is not None:
            for i, row in enumerate(v):
                if len(row) != n_cols:
                    raise ValueError(
                        f"elevation_values row {i} has {len(row)} cols, expected {n_cols}"
                    )
        return v

    # --- Convenience helpers ---

    @property
    def elevation_m(self) -> np.ndarray:
        """Return the elevation grid as a 2D NumPy float64 array."""
        return np.array(self.elevation_values, dtype=np.float64)

    @property
    def shape(self) -> tuple:
        return (self.n_rows, self.n_cols)


# ---------------------------------------------------------------------------
# Drainage Network
# ---------------------------------------------------------------------------

class DrainageNode(BaseModel):
    """A single node (junction / manhole / outfall) in the drainage network."""

    node_id: str = Field(..., description="Unique node identifier")
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    elevation_m: float = Field(..., description="Invert elevation in metres")
    capacity_m3_s: float = Field(
        ..., ge=0.0, description="Maximum through-flow capacity in m³/s"
    )


class DrainageEdge(BaseModel):
    """A directed conduit/pipe connecting two drainage nodes."""

    edge_id: str = Field(..., description="Unique edge identifier")
    from_node: str = Field(..., description="Upstream node_id")
    to_node: str = Field(..., description="Downstream node_id")
    length_m: float = Field(..., gt=0.0, description="Conduit length in metres")
    diameter_m: float = Field(..., gt=0.0, description="Pipe inner diameter in metres")
    capacity_m3_s: float = Field(
        ..., ge=0.0, description="Maximum flow capacity in m³/s"
    )


class DrainageNetwork(BaseModel):
    """
    A directed graph representation of the storm-water drainage network.

    Nodes represent junctions, manholes, or outfall points.
    Edges represent pipes, culverts, or open channels connecting them.
    """

    study_area: StudyArea
    nodes: List[DrainageNode]
    edges: List[DrainageEdge]
    data_source: str = Field(default="UNKNOWN")

    @field_validator("edges")
    @classmethod
    def check_edge_refs(cls, edges, info):
        """Ensure every edge references nodes that exist in the node list."""
        nodes = info.data.get("nodes")
        if nodes is None:
            return edges
        node_ids = {n.node_id for n in nodes}
        for e in edges:
            if e.from_node not in node_ids:
                raise ValueError(
                    f"Edge '{e.edge_id}' references unknown from_node '{e.from_node}'"
                )
            if e.to_node not in node_ids:
                raise ValueError(
                    f"Edge '{e.edge_id}' references unknown to_node '{e.to_node}'"
                )
        return edges


# ---------------------------------------------------------------------------
# Road Network
# ---------------------------------------------------------------------------

class RoadSegment(BaseModel):
    """A single road segment with start and end coordinates."""

    road_id: str = Field(..., description="Unique road segment identifier")
    start_lat: float = Field(..., ge=-90.0, le=90.0)
    start_lon: float = Field(..., ge=-180.0, le=180.0)
    end_lat: float = Field(..., ge=-90.0, le=90.0)
    end_lon: float = Field(..., ge=-180.0, le=180.0)
    road_name: str = Field(..., description="Human-readable road name")
    length_m: float = Field(..., gt=0.0, description="Approximate segment length in metres")


class RoadNetwork(BaseModel):
    """Collection of road segments within the study area."""

    study_area: StudyArea
    segments: List[RoadSegment]
    data_source: str = Field(default="UNKNOWN")


# ---------------------------------------------------------------------------
# Curve Number Grid & LULC
# ---------------------------------------------------------------------------

class CurveNumberGrid(BaseModel):
    """
    Spatially distributed SCS Curve Number (CN) grid.
    Values represent runoff potential across cells (0.0 - 100.0).
    """

    study_area: StudyArea
    n_rows: int = Field(..., gt=0)
    n_cols: int = Field(..., gt=0)
    cell_size_m: float = Field(..., gt=0.0)
    cn_values: List[List[float]] = Field(..., description="2D list of CN values [0-100]")
    data_source: str = Field(default="UNKNOWN")

    @field_validator("cn_values")
    @classmethod
    def check_dimensions_and_values(cls, v, info):
        n_rows = info.data.get("n_rows")
        n_cols = info.data.get("n_cols")
        if n_rows is not None and len(v) != n_rows:
            raise ValueError(f"cn_values has {len(v)} rows, expected {n_rows}")
        if n_cols is not None:
            for i, row in enumerate(v):
                if len(row) != n_cols:
                    raise ValueError(f"cn_values row {i} has {len(row)} cols, expected {n_cols}")
                for val in row:
                    if val < 0.0 or val > 100.0:
                        raise ValueError(f"CN values must be in range [0, 100], got {val}")
        return v

    @property
    def cn_array(self) -> np.ndarray:
        """Return Curve Numbers as a 2D NumPy float64 array."""
        return np.array(self.cn_values, dtype=np.float64)


# ---------------------------------------------------------------------------
# Consolidated GIS Dataset Contract
# ---------------------------------------------------------------------------

class GISDataset(BaseModel):
    """
    Consolidated GIS Dataset contract consumed by the flood routing engine
    and visualization layers.
    """

    study_area: StudyArea
    dem: DEMGrid
    cn_grid: CurveNumberGrid
    roads: Optional[RoadNetwork] = None
    drainage: Optional[DrainageNetwork] = None
    buildings_geojson: Optional[dict] = None
    data_source: str = Field(default="UNKNOWN")
