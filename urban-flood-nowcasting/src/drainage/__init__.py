"""
Drainage module for the Urban Flood Nowcasting System.

Models the underground storm drainage network (pipes, inlets, manholes, junctions, and outfalls).
Provides 1D hydraulic conveyance calculations, bottleneck detection, and surcharge/overflow estimation.
"""

from src.drainage.models import DrainageNode, DrainageEdge
from src.drainage.network import DrainageNetwork, build_synthetic_drainage_network

__all__ = [
    "DrainageNode",
    "DrainageEdge",
    "DrainageNetwork",
    "build_synthetic_drainage_network",
]
