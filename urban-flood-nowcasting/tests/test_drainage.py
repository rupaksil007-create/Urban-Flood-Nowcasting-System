"""
Unit tests for Drainage Network Graph and 1D Hydraulics (src/drainage/).
"""

import pytest
import numpy as np
from src.drainage.models import DrainageNode, DrainageEdge
from src.drainage.network import DrainageNetwork, build_synthetic_drainage_network


class TestDrainageModels:
    """Tests for DrainageNode and DrainageEdge data models."""

    def test_node_creation(self):
        node = DrainageNode(
            id="DN-TEST",
            x=88.43,
            y=22.57,
            elevation=4.0,
            node_type="inlet",
            max_capacity=1.5,
            grid_row=10,
            grid_col=12,
        )
        assert node.id == "DN-TEST"
        assert node.max_capacity == 1.5
        assert node.is_overloaded is False

    def test_edge_manning_capacity_auto_compute(self):
        # Full pipe: D = 0.6 m, Slope = 0.001 (1/1000), n = 0.013
        edge = DrainageEdge(
            id="DE-TEST",
            upstream_node="DN-01",
            downstream_node="DN-02",
            length=500.0,
            slope=0.001,
            diameter=0.60,
            manning_n=0.013,
        )
        # Expected Manning: Q = (1/0.013) * (pi*0.6^2/4) * (0.6/4)^(2/3) * sqrt(0.001)
        area = np.pi * (0.6 ** 2) / 4.0
        r_hyd = 0.6 / 4.0
        expected_q = (1.0 / 0.013) * area * (r_hyd ** (2.0 / 3.0)) * np.sqrt(0.001)
        assert np.isclose(edge.capacity, expected_q, rtol=1e-3)
        assert edge.capacity > 0.0


class TestDrainageNetworkGraph:
    """Tests for DrainageNetwork graph operations and flow routing."""

    @pytest.fixture
    def simple_network(self):
        net = DrainageNetwork("Simple 3-Node Test Network")
        net.add_node(DrainageNode(id="N1", x=0, y=0, elevation=5.0, node_type="inlet", max_capacity=2.0))
        net.add_node(DrainageNode(id="N2", x=1, y=0, elevation=4.0, node_type="junction", max_capacity=2.0))
        net.add_node(DrainageNode(id="N3", x=2, y=0, elevation=3.0, node_type="outfall", max_capacity=5.0))

        # Edge from N1 to N2 with capacity 1.0 m3/s
        net.add_edge(DrainageEdge(id="E1", upstream_node="N1", downstream_node="N2", length=100, slope=0.01, diameter=0.6, capacity=1.0))
        # Edge from N2 to N3 with capacity 1.5 m3/s
        net.add_edge(DrainageEdge(id="E2", upstream_node="N2", downstream_node="N3", length=100, slope=0.01, diameter=0.8, capacity=1.5))
        return net

    def test_add_duplicate_node_rejected(self, simple_network):
        with pytest.raises(ValueError, match="already exists"):
            simple_network.add_node(DrainageNode(id="N1", x=0, y=0, elevation=5.0, max_capacity=1.0))

    def test_add_edge_missing_node_rejected(self, simple_network):
        with pytest.raises(ValueError, match="does not exist"):
            simple_network.add_edge(DrainageEdge(id="EX", upstream_node="N1", downstream_node="NON_EXISTENT", length=100, slope=0.01, diameter=0.5))

    def test_routing_within_capacity(self, simple_network):
        # Inflow of 0.8 m3/s at N1 (< capacity of 1.0)
        inflows = {"N1": 0.8, "N2": 0.0, "N3": 0.0}
        res = simple_network.route_inflows(inflows)

        assert res["total_inflow_m3_s"] == 0.8
        assert res["total_surcharge_m3_s"] == 0.0
        assert res["total_outfall_discharge_m3_s"] == 0.8
        assert res["overloaded_nodes_count"] == 0
        assert res["overloaded_edges_count"] == 0

    def test_routing_with_overload_and_surcharge(self, simple_network):
        # Inflow of 1.6 m3/s at N1 (> Edge E1 capacity of 1.0)
        inflows = {"N1": 1.6, "N2": 0.0, "N3": 0.0}
        res = simple_network.route_inflows(inflows)

        assert res["total_inflow_m3_s"] == 1.6
        # N1 can only convey 1.0 downstream, so 0.6 surcharges at N1
        assert np.isclose(res["total_surcharge_m3_s"], 0.6)
        assert np.isclose(res["total_outfall_discharge_m3_s"], 1.0)
        assert res["overloaded_nodes_count"] == 1
        assert res["overloaded_nodes"][0]["node_id"] == "N1"
        assert np.isclose(res["overloaded_nodes"][0]["surcharge_m3_s"], 0.6)

    def test_synthetic_sector_v_network_build(self):
        net = build_synthetic_drainage_network(n_rows=50, n_cols=50)
        stats = net.get_network_statistics()
        assert stats["node_count"] == 8
        assert stats["edge_count"] == 7
        assert stats["total_nodal_capacity_m3_s"] > 0
        assert stats["total_conduit_capacity_m3_s"] > 0
