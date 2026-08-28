"""
GIS module for the Urban Flood Nowcasting System.

Provides data models, synthetic generators, and loader interfaces for:
  - Digital Elevation Model (DEM) raster grids
  - Drainage network (nodes + edges as a directed graph)
  - Road network segments

DESIGN NOTE:
  This module is built as a clean interface layer so that synthetic data can be
  used during development and seamlessly replaced by real GIS files (GeoTIFF,
  GeoJSON) when they become available — without modifying the flood engine or
  the frontend dashboard.
"""
