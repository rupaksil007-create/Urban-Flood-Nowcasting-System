"""
Directed Graph Drainage Network Engine for FLOOD PULSE.

Implements a 1D hydraulic network model of stormwater pipes, manholes, and outfalls.
Routes inflows downstream, calculates conduit conveyance, detects bottlenecks,
and computes manhole surcharge volumes that back-propagate onto the 2D surface.

=============================================================================
MATHEMATICAL & HYDRAULIC ASSUMPTIONS:
=============================================================================
1. Manning's Equation for Gravity Conduit Capacity:
     Q_cap = (1 / n) * A * R^(2/3) * S^(1/2)
   where A = π D² / 4 (full flow area), R = D / 4 (hydraulic radius),
   S = bed slope (m/m), n = Manning's roughness coefficient (0.013).
2. Directed Acyclic Graph (DAG) Flow Routing:
   Stormwater conveys strictly in the direction of downstream hydraulic gradient
   toward designated outfall receptors (e.g. Kestopur Canal).
3. Surcharge & Mass Balance:
   When total nodal arrival (surface inlet capture + upstream pipe inflow) exceeds
   downstream pipe or node conveyance capacity, the excess flow cannot enter the pipe
   and surcharges back onto the street surface:
     Q_surcharge = max(0, Q_arrival - Q_capacity)
     Q_conveyed  = min(Q_arrival, Q_capacity)
4. Synthetic Status:
   Default geometry represents Salt Lake Sector V network schema (SYNTHETIC DEMO DATA).
=============================================================================
"""

from __future__ import annotations

from typing import Dict, List, Optional, Any, Tuple
import numpy as np

from src.drainage.models import DrainageNode, DrainageEdge


class DrainageNetwork:
    """
    Directed Graph representation of the stormwater drainage system.
    """

    def __init__(self, name: str = "Salt Lake Sector V Drainage System"):
        self.name = name
        self.nodes: Dict[str, DrainageNode] = {}
        self.edges: Dict[str, DrainageEdge] = {}
        # Adjacency structures
        self.out_edges: Dict[str, List[str]] = {}  # node_id -> list of edge_ids leaving node
        self.in_edges: Dict[str, List[str]] = {}   # node_id -> list of edge_ids entering node
        self.data_source: str = "SYNTHETIC DEMO DATA — NOT REAL GIS DATA"

    def add_node(self, node: DrainageNode) -> None:
        """Adds a drainage node (inlet, manhole, outfall) to the network."""
        if node.id in self.nodes:
            raise ValueError(f"Node with id '{node.id}' already exists in drainage network")
        self.nodes[node.id] = node
        self.out_edges[node.id] = []
        self.in_edges[node.id] = []

    def add_edge(self, edge: DrainageEdge) -> None:
        """Adds a directed conduit edge connecting two existing nodes."""
        if edge.id in self.edges:
            raise ValueError(f"Edge with id '{edge.id}' already exists in drainage network")
        if edge.upstream_node not in self.nodes:
            raise ValueError(f"Upstream node '{edge.upstream_node}' does not exist in network")
        if edge.downstream_node not in self.nodes:
            raise ValueError(f"Downstream node '{edge.downstream_node}' does not exist in network")

        # Ensure capacity is calculated
        if edge.capacity is None or edge.capacity <= 0:
            edge.capacity = self.calculate_edge_capacity(
                diameter=edge.diameter,
                slope=edge.slope,
                manning_n=edge.manning_n,
            )

        self.edges[edge.id] = edge
        self.out_edges[edge.upstream_node].append(edge.id)
        self.in_edges[edge.downstream_node].append(edge.id)

    @staticmethod
    def calculate_edge_capacity(
        diameter: float,
        slope: float,
        manning_n: float = 0.013,
    ) -> float:
        """
        Computes gravity full-pipe capacity using Manning's equation (m³/s).
        """
        if diameter <= 0 or slope <= 0 or manning_n <= 0:
            raise ValueError("diameter, slope, and manning_n must be strictly positive")

        area = np.pi * (diameter ** 2) / 4.0
        r_hyd = diameter / 4.0
        q_cap = (1.0 / manning_n) * area * (r_hyd ** (2.0 / 3.0)) * np.sqrt(slope)
        return float(q_cap)

    def _get_topological_node_order(self) -> List[str]:
        """
        Computes topological order of nodes from upstream to downstream.
        """
        in_degree = {nid: len(self.in_edges[nid]) for nid in self.nodes}
        queue = [nid for nid, deg in in_degree.items() if deg == 0]
        ordered = []

        while queue:
            curr = queue.pop(0)
            ordered.append(curr)
            for eid in self.out_edges[curr]:
                down_node = self.edges[eid].downstream_node
                in_degree[down_node] -= 1
                if in_degree[down_node] == 0:
                    queue.append(down_node)

        # If graph has cycles or disconnected parts, append remaining
        if len(ordered) < len(self.nodes):
            for nid in self.nodes:
                if nid not in ordered:
                    ordered.append(nid)

        return ordered

    def route_inflows(
        self,
        nodal_surface_inflows_m3_s: Dict[str, float],
    ) -> Dict[str, Any]:
        """
        Routes surface stormwater inflows through the drainage graph.

        Args:
            nodal_surface_inflows_m3_s: Mapping of node_id to incoming surface water discharge (m³/s).

        Returns:
            Dictionary with routing results, surcharges, and overloaded components.
        """
        # Reset current flows
        for n in self.nodes.values():
            n.current_inflow_m3_s = 0.0
            n.surcharged_flow_m3_s = 0.0
            n.is_overloaded = False

        for e in self.edges.values():
            e.current_flow_m3_s = 0.0
            e.is_overloaded = False

        topological_order = self._get_topological_node_order()
        total_inflow_m3_s = 0.0
        total_surcharge_m3_s = 0.0
        total_outfall_discharge_m3_s = 0.0

        for nid in topological_order:
            node = self.nodes[nid]
            direct_inflow = nodal_surface_inflows_m3_s.get(nid, 0.0)
            total_inflow_m3_s += direct_inflow

            # Upstream pipe contributions
            pipe_inflow = sum(self.edges[eid].current_flow_m3_s for eid in self.in_edges[nid])
            total_arrival = direct_inflow + pipe_inflow
            node.current_inflow_m3_s = total_arrival

            # Check downstream conveyance capacity
            outgoing_edge_ids = self.out_edges[nid]
            if not outgoing_edge_ids:
                # Outfall node or terminal sink
                if node.node_type == "outfall":
                    # Outfall discharges safely into receiving water body (e.g. Kestopur Canal)
                    conveyance_cap = node.max_capacity
                    if total_arrival > conveyance_cap:
                        node.is_overloaded = True
                        surcharge = total_arrival - conveyance_cap
                        node.surcharged_flow_m3_s = surcharge
                        total_surcharge_m3_s += surcharge
                        total_outfall_discharge_m3_s += conveyance_cap
                    else:
                        total_outfall_discharge_m3_s += total_arrival
                else:
                    # Non-outfall terminal node
                    conveyance_cap = node.max_capacity
                    if total_arrival > conveyance_cap:
                        node.is_overloaded = True
                        node.surcharged_flow_m3_s = total_arrival - conveyance_cap
                        total_surcharge_m3_s += node.surcharged_flow_m3_s
                continue

            # Node with downstream outgoing conduits
            total_downstream_pipe_cap = sum(self.edges[eid].capacity for eid in outgoing_edge_ids)
            effective_cap = min(node.max_capacity, total_downstream_pipe_cap)

            if total_arrival > effective_cap:
                node.is_overloaded = True
                surcharge = total_arrival - effective_cap
                node.surcharged_flow_m3_s = surcharge
                total_surcharge_m3_s += surcharge
                conveyed = effective_cap
            else:
                surcharge = 0.0
                conveyed = total_arrival

            # Partition conveyed flow into outgoing edges proportional to pipe capacity
            for eid in outgoing_edge_ids:
                edge = self.edges[eid]
                prop = edge.capacity / total_downstream_pipe_cap if total_downstream_pipe_cap > 0 else 1.0 / len(outgoing_edge_ids)
                allocated = conveyed * prop
                edge.current_flow_m3_s = allocated
                if allocated > edge.capacity:
                    edge.is_overloaded = True

        overloaded_nodes = [n for n in self.nodes.values() if n.is_overloaded]
        overloaded_edges = [e for e in self.edges.values() if e.is_overloaded]

        return {
            "total_inflow_m3_s": round(total_inflow_m3_s, 4),
            "total_conveyed_m3_s": round(total_inflow_m3_s - total_surcharge_m3_s, 4),
            "total_surcharge_m3_s": round(total_surcharge_m3_s, 4),
            "total_outfall_discharge_m3_s": round(total_outfall_discharge_m3_s, 4),
            "overloaded_nodes_count": len(overloaded_nodes),
            "overloaded_edges_count": len(overloaded_edges),
            "overloaded_nodes": [
                {
                    "node_id": n.id,
                    "type": n.node_type,
                    "max_capacity": n.max_capacity,
                    "current_inflow": round(n.current_inflow_m3_s, 3),
                    "surcharge_m3_s": round(n.surcharged_flow_m3_s, 3),
                    "grid_pos": [n.grid_row, n.grid_col],
                    "coordinates": [n.y, n.x],
                }
                for n in overloaded_nodes
            ],
            "overloaded_edges": [
                {
                    "edge_id": e.id,
                    "from_node": e.upstream_node,
                    "to_node": e.downstream_node,
                    "capacity": round(e.capacity, 3),
                    "current_flow": round(e.current_flow_m3_s, 3),
                }
                for e in overloaded_edges
            ],
        }

    def get_network_statistics(self) -> Dict[str, Any]:
        """Returns structural and capacity summary of the drainage network."""
        total_node_cap = sum(n.max_capacity for n in self.nodes.values())
        total_edge_cap = sum(e.capacity for e in self.edges.values())
        return {
            "name": self.name,
            "node_count": len(self.nodes),
            "edge_count": len(self.edges),
            "total_nodal_capacity_m3_s": round(total_node_cap, 2),
            "total_conduit_capacity_m3_s": round(total_edge_cap, 2),
            "data_source": self.data_source,
        }


def build_synthetic_drainage_network(
    n_rows: int = 50,
    n_cols: int = 50,
) -> DrainageNetwork:
    """
    Constructs the canonical synthetic drainage network for Salt Lake Sector V,
    mapping nodes to representative DEM grid coordinates.
    """
    net = DrainageNetwork(name="Salt Lake Sector V Storm Drainage Network")

    # Map geographic lat/lon to grid row/col
    # Bounds: lat 22.5650 to 22.5850, lon 88.4200 to 88.4450
    def lat_to_row(lat: float) -> int:
        return int(np.clip(int((22.5850 - lat) / 0.0200 * n_rows), 0, n_rows - 1))

    def lon_to_col(lon: float) -> int:
        return int(np.clip(int((lon - 88.4200) / 0.0250 * n_cols), 0, n_cols - 1))

    raw_nodes = [
        ("DN-01", 88.4220, 22.5680, 4.3, "inlet", 0.8),
        ("DN-02", 88.4280, 22.5700, 4.2, "manhole", 1.0),
        ("DN-03", 88.4330, 22.5720, 4.1, "inlet", 1.2),
        ("DN-04", 88.4260, 22.5740, 4.0, "manhole", 1.5),
        ("DN-05", 88.4310, 22.5760, 3.9, "junction", 1.8),
        ("DN-06", 88.4360, 22.5780, 3.8, "inlet", 2.0),
        ("DN-07", 88.4320, 22.5810, 3.6, "junction", 2.5),
        ("DN-OUT", 88.4350, 22.5835, 3.2, "outfall", 5.0),
    ]

    for nid, lon, lat, elev, ntype, cap in raw_nodes:
        net.add_node(
            DrainageNode(
                id=nid,
                x=lon,
                y=lat,
                elevation=elev,
                node_type=ntype,
                max_capacity=cap,
                grid_row=lat_to_row(lat),
                grid_col=lon_to_col(lon),
            )
        )

    raw_edges = [
        ("DE-01", "DN-01", "DN-02", 720.0, 0.0005, 0.60, 0.8),
        ("DE-02", "DN-02", "DN-04", 480.0, 0.0006, 0.60, 1.0),
        ("DE-03", "DN-03", "DN-05", 520.0, 0.0005, 0.75, 1.2),
        ("DE-04", "DN-04", "DN-05", 560.0, 0.0005, 0.75, 1.5),
        ("DE-05", "DN-05", "DN-07", 600.0, 0.0006, 0.90, 1.8),
        ("DE-06", "DN-06", "DN-07", 400.0, 0.0006, 0.90, 2.0),
        ("DE-07", "DN-07", "DN-OUT", 320.0, 0.0008, 1.20, 2.5),
    ]

    for eid, u, v, length, slope, diam, cap in raw_edges:
        net.add_edge(
            DrainageEdge(
                id=eid,
                upstream_node=u,
                downstream_node=v,
                length=length,
                slope=slope,
                diameter=diam,
                capacity=cap,
            )
        )

    return net


def build_drainage_network_from_gis(
    gis_net: "src.gis.models.DrainageNetwork",
    dem: "src.gis.models.DEMGrid",
) -> DrainageNetwork:
    """
    Constructs a DrainageNetwork graph from the Pydantic GIS model,
    mapping node coordinates to the computational grid row and column.
    """
    net = DrainageNetwork(name="Storm Drainage Network")
    net.data_source = gis_net.data_source

    lat_span = dem.study_area.max_lat - dem.study_area.min_lat
    lon_span = dem.study_area.max_lon - dem.study_area.min_lon

    for gnode in gis_net.nodes:
        # Calculate grid row and col
        if lat_span > 0:
            row = int(((dem.study_area.max_lat - gnode.latitude) / lat_span) * dem.n_rows)
        else:
            row = 0
        if lon_span > 0:
            col = int(((gnode.longitude - dem.study_area.min_lon) / lon_span) * dem.n_cols)
        else:
            col = 0
            
        row = max(0, min(dem.n_rows - 1, row))
        col = max(0, min(dem.n_cols - 1, col))

        # Determine node type from id prefix or default to junction/manhole
        nid_upper = gnode.node_id.upper()
        if "OUT" in nid_upper:
            ntype = "outfall"
        elif "IN" in nid_upper:
            ntype = "inlet"
        else:
            ntype = "manhole"

        net.add_node(
            DrainageNode(
                id=gnode.node_id,
                x=gnode.longitude,
                y=gnode.latitude,
                elevation=gnode.elevation_m,
                node_type=ntype,
                max_capacity=gnode.capacity_m3_s,
                grid_row=row,
                grid_col=col,
            )
        )

    for gedge in gis_net.edges:
        # Estimate slope from node elevation differences if available, default to 0.001
        up_node = net.nodes.get(gedge.from_node)
        down_node = net.nodes.get(gedge.to_node)
        if up_node and down_node and gedge.length_m > 0:
            slope = (up_node.elevation - down_node.elevation) / gedge.length_m
            if slope <= 0:
                slope = 0.001
        else:
            slope = 0.001

        net.add_edge(
            DrainageEdge(
                id=gedge.edge_id,
                upstream_node=gedge.from_node,
                downstream_node=gedge.to_node,
                length=gedge.length_m,
                slope=slope,
                diameter=gedge.diameter_m,
                capacity=gedge.capacity_m3_s,
            )
        )

    return net

