"""
Drainage Data Models for FLOOD PULSE.

Defines Pydantic models for drainage nodes, conduits (edges), and surcharge states
in the urban stormwater drainage graph.
"""

from typing import Optional, Literal
from pydantic import BaseModel, Field, model_validator
import numpy as np


class DrainageNode(BaseModel):
    """
    Represents a point asset in the stormwater drainage network
    (e.g., street inlet, manhole, junction, outfall, pumping station).
    """

    id: str = Field(..., description="Unique node identifier (e.g., 'DN-01')")
    x: float = Field(..., description="Longitude or Cartesian X coordinate")
    y: float = Field(..., description="Latitude or Cartesian Y coordinate")
    elevation: float = Field(..., description="Invert/ground elevation in metres above MSL")
    node_type: Literal["inlet", "manhole", "junction", "outfall", "pump"] = Field(
        default="inlet",
        description="Functional type of drainage node"
    )
    max_capacity: float = Field(
        ...,
        ge=0.0,
        description="Maximum through-flow / intake capacity in m³/s"
    )
    grid_row: Optional[int] = Field(
        default=None,
        ge=0,
        description="Row index on the DEM surface grid"
    )
    grid_col: Optional[int] = Field(
        default=None,
        ge=0,
        description="Column index on the DEM surface grid"
    )
    current_inflow_m3_s: float = Field(
        default=0.0,
        ge=0.0,
        description="Current inflow arriving at node in m³/s"
    )
    surcharged_flow_m3_s: float = Field(
        default=0.0,
        ge=0.0,
        description="Excess flow exceeding capacity overflowing onto surface in m³/s"
    )
    is_overloaded: bool = Field(
        default=False,
        description="Flag indicating whether node capacity is exceeded"
    )


class DrainageEdge(BaseModel):
    """
    Represents a directed conduit (circular pipe, box culvert, or open channel)
    transporting stormwater from an upstream node to a downstream node.
    """

    id: str = Field(..., description="Unique edge identifier (e.g., 'DE-01')")
    upstream_node: str = Field(..., description="Upstream node ID")
    downstream_node: str = Field(..., description="Downstream node ID")
    length: float = Field(..., gt=0.0, description="Conduit length in metres")
    slope: float = Field(..., gt=0.0, description="Conduit bed slope (m/m, strictly positive)")
    diameter: float = Field(..., gt=0.0, description="Pipe inner diameter in metres")
    manning_n: float = Field(
        default=0.013,
        gt=0.0,
        description="Manning's roughness coefficient (default 0.013 for concrete pipes)"
    )
    capacity: Optional[float] = Field(
        default=None,
        ge=0.0,
        description="Full-flow hydraulic capacity in m³/s (computed if None)"
    )
    current_flow_m3_s: float = Field(
        default=0.0,
        ge=0.0,
        description="Current flow conveyed through edge in m³/s"
    )
    is_overloaded: bool = Field(
        default=False,
        description="Flag indicating if conveyed flow exceeds edge capacity"
    )

    @model_validator(mode="after")
    def compute_capacity_if_missing(self) -> "DrainageEdge":
        """Computes Manning full-pipe capacity Q = (1/n) * A * R^(2/3) * S^(1/2) if not specified."""
        if self.capacity is None:
            if self.diameter > 0 and self.slope > 0 and self.manning_n > 0:
                area = np.pi * (self.diameter ** 2) / 4.0
                r_hyd = self.diameter / 4.0
                q_cap = (1.0 / self.manning_n) * area * (r_hyd ** (2.0 / 3.0)) * np.sqrt(self.slope)
                self.capacity = float(q_cap)
            else:
                self.capacity = 1.0
        return self
