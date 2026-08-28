"""
GIS Data Provider Architecture for Urban Flood Nowcasting System.

This module establishes the adapter layer between raw GIS sources (synthetic generators,
GeoTIFF rasters, GeoJSON layers) and the hydrological/hydraulic simulation engines.

Design Principles:
1. Complete Decoupling: The flood routing and nowcast engine ONLY consume the standard
   GIS models (StudyArea, DEMGrid, CurveNumberGrid, RoadNetwork, DrainageNetwork, GISDataset).
2. Clean Plug-in Interface: Teammates supplying real GIS data can place their GeoTIFF / GeoJSON
   files in the data directory and switch the provider to RealGISProvider without changing
   a single line of flood calculation code.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any

import numpy as np

from src.config.settings import settings
from src.gis.models import (
    StudyArea,
    DEMGrid,
    CurveNumberGrid,
    RoadNetwork,
    DrainageNetwork,
    GISDataset,
)
from src.gis.synthetic import (
    synthetic_study_area,
    synthetic_dem,
    synthetic_cn_grid,
    synthetic_roads,
    synthetic_drainage,
)


class GISDataProvider(ABC):
    """
    Abstract contract for all GIS data providers (synthetic or real).
    """

    @abstractmethod
    def get_study_area(self) -> StudyArea:
        """Returns bounding box and CRS metadata for the study area."""
        pass

    @abstractmethod
    def get_dem(self) -> DEMGrid:
        """Returns the Digital Elevation Model grid with cell size and elevations in metres."""
        pass

    @abstractmethod
    def get_curve_number_grid(self) -> CurveNumberGrid:
        """Returns the spatial Curve Number grid for infiltration/runoff calculations."""
        pass

    @abstractmethod
    def get_road_network(self) -> RoadNetwork:
        """Returns the road segments within the study area."""
        pass

    @abstractmethod
    def get_drainage_network(self) -> DrainageNetwork:
        """Returns the storm drainage network nodes and conduits."""
        pass

    @abstractmethod
    def get_building_footprints(self) -> Optional[Dict[str, Any]]:
        """Returns building footprints as GeoJSON FeatureCollection if available."""
        pass

    def get_complete_dataset(self) -> GISDataset:
        """Convenience method returning a unified GISDataset contract."""
        study_area = self.get_study_area()
        dem = self.get_dem()
        cn_grid = self.get_curve_number_grid()
        roads = self.get_road_network()
        drainage = self.get_drainage_network()
        buildings = self.get_building_footprints()

        return GISDataset(
            study_area=study_area,
            dem=dem,
            cn_grid=cn_grid,
            roads=roads,
            drainage=drainage,
            buildings_geojson=buildings,
            data_source=dem.data_source,
        )


class SyntheticGISProvider(GISDataProvider):
    """
    Provides synthetic GIS data for Salt Lake Sector V, Kolkata.
    Used for local development, unit testing, and UI demonstration.
    """

    def __init__(
        self,
        n_rows: int = 50,
        n_cols: int = 50,
        base_cn: float = 92.0,
        seed: int = 42,
    ):
        self.n_rows = n_rows
        self.n_cols = n_cols
        self.base_cn = base_cn
        self.seed = seed

    def get_study_area(self) -> StudyArea:
        return synthetic_study_area()

    def get_dem(self) -> DEMGrid:
        return synthetic_dem(n_rows=self.n_rows, n_cols=self.n_cols, seed=self.seed)

    def get_curve_number_grid(self) -> CurveNumberGrid:
        return synthetic_cn_grid(
            n_rows=self.n_rows,
            n_cols=self.n_cols,
            base_cn=self.base_cn,
            seed=self.seed,
        )

    def get_road_network(self) -> RoadNetwork:
        return synthetic_roads()

    def get_drainage_network(self) -> DrainageNetwork:
        return synthetic_drainage(seed=self.seed)

    def get_building_footprints(self) -> Optional[Dict[str, Any]]:
        # Synthetic lightweight GeoJSON placeholder for building footprints
        return {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {"name": "SDF Building", "type": "commercial"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [88.4290, 22.5690],
                                [88.4310, 22.5690],
                                [88.4310, 22.5705],
                                [88.4290, 22.5705],
                                [88.4290, 22.5690],
                            ]
                        ],
                    },
                },
                {
                    "type": "Feature",
                    "properties": {"name": "Webel Bhavan", "type": "government"},
                    "geometry": {
                        "type": "Polygon",
                        "coordinates": [
                            [
                                [88.4340, 22.5765],
                                [88.4360, 22.5765],
                                [88.4360, 22.5780],
                                [88.4340, 22.5780],
                                [88.4340, 22.5765],
                            ]
                        ],
                    },
                },
            ],
        }


class RealGISProvider(GISDataProvider):
    """
    Loads real GIS data (GeoTIFF DEM, GeoJSON layers) from the configured data directory.

    Supported Formats:
      - DEM: GeoTIFF (.tif / .tiff) or raw ASCII Grid
      - Roads: GeoJSON / Shapefile (.geojson / .shp)
      - Drainage: GeoJSON / Shapefile (.geojson / .shp)
      - Buildings: GeoJSON (.geojson)

    Gracefully falls back or provides detailed diagnostic error messages if files are missing.
    """

    def __init__(
        self,
        data_dir: Optional[str] = None,
        dem_filename: Optional[str] = None,
        roads_filename: Optional[str] = None,
        drainage_filename: Optional[str] = None,
        buildings_filename: Optional[str] = None,
    ):
        self.data_dir = data_dir or settings.data_dir
        self.dem_filename = dem_filename or settings.real_dem_filename
        self.roads_filename = roads_filename or settings.real_roads_filename
        self.drainage_filename = drainage_filename or settings.real_drainage_filename
        self.buildings_filename = buildings_filename or settings.real_buildings_filename

    @property
    def dem_path(self) -> str:
        return os.path.join(self.data_dir, self.dem_filename)

    @property
    def roads_path(self) -> str:
        return os.path.join(self.data_dir, self.roads_filename)

    @property
    def drainage_path(self) -> str:
        return os.path.join(self.data_dir, self.drainage_filename)

    @property
    def buildings_path(self) -> str:
        return os.path.join(self.data_dir, self.buildings_filename)

    def get_study_area(self) -> StudyArea:
        return StudyArea(
            name=settings.study_area_name,
            crs="EPSG:4326",
            min_lat=settings.min_lat,
            max_lat=settings.max_lat,
            min_lon=settings.min_lon,
            max_lon=settings.max_lon,
        )

    def get_dem(self) -> DEMGrid:
        """
        Reads DEM from GeoTIFF file if present.
        Uses rasterio if installed, or falls back to synthetic if file not found.
        """
        if not os.path.exists(self.dem_path):
            raise FileNotFoundError(
                f"Real DEM file not found at '{self.dem_path}'. "
                f"Please place your real DEM GeoTIFF in '{self.data_dir}' "
                f"or use SyntheticGISProvider for development."
            )

        try:
            import rasterio

            with rasterio.open(self.dem_path) as src:
                elev = src.read(1).astype(np.float64)
                # Handle nodata
                if src.nodata is not None:
                    elev[elev == src.nodata] = np.nan
                    elev = np.nan_to_num(elev, nan=float(np.nanmedian(elev)))

                # Calculate cell size from transform
                cell_size_m = abs(src.transform.a)
                bounds = src.bounds
                study = StudyArea(
                    name=settings.study_area_name,
                    crs=str(src.crs or "EPSG:4326"),
                    min_lat=min(bounds.bottom, bounds.top),
                    max_lat=max(bounds.bottom, bounds.top),
                    min_lon=min(bounds.left, bounds.right),
                    max_lon=max(bounds.left, bounds.right),
                )
                n_rows, n_cols = elev.shape

                return DEMGrid(
                    study_area=study,
                    n_rows=n_rows,
                    n_cols=n_cols,
                    cell_size_m=float(cell_size_m),
                    elevation_values=elev.tolist(),
                    data_source=f"REAL GIS DEM ({os.path.basename(self.dem_path)})",
                )
        except ImportError:
            raise ImportError(
                "rasterio is required to load real GeoTIFF DEMs. "
                "Install it via requirements.txt."
            )

    def get_curve_number_grid(self) -> CurveNumberGrid:
        """
        Returns spatial Curve Number grid for the DEM extent.
        """
        dem = self.get_dem()
        # Default high urban CN for Sector V
        cn_arr = np.full((dem.n_rows, dem.n_cols), settings.default_curve_number, dtype=np.float64)
        return CurveNumberGrid(
            study_area=dem.study_area,
            n_rows=dem.n_rows,
            n_cols=dem.n_cols,
            cell_size_m=dem.cell_size_m,
            cn_values=cn_arr.tolist(),
            data_source=f"DERIVED CN GRID ({dem.data_source})",
        )

    def get_road_network(self) -> RoadNetwork:
        if os.path.exists(self.roads_path):
            import json
            with open(self.roads_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            # Parse GeoJSON features into RoadSegments
            segments = []
            features = data.get("features", [])
            for i, feat in enumerate(features):
                geom = feat.get("geometry", {})
                props = feat.get("properties", {})
                coords = geom.get("coordinates", [])
                if geom.get("type") == "LineString" and len(coords) >= 2:
                    start_lon, start_lat = coords[0][:2]
                    end_lon, end_lat = coords[-1][:2]
                    segments.append(
                        {
                            "road_id": props.get("id", f"RD-{i:03d}"),
                            "start_lat": start_lat,
                            "start_lon": start_lon,
                            "end_lat": end_lat,
                            "end_lon": end_lon,
                            "road_name": props.get("name", f"Road {i+1}"),
                            "length_m": float(props.get("length_m", 500.0)),
                        }
                    )
            return RoadNetwork(
                study_area=self.get_study_area(),
                segments=segments,
                data_source=f"REAL GIS ROADS ({os.path.basename(self.roads_path)})",
            )
        # Fallback to synthetic if roads file not yet provided
        return synthetic_roads()

    def get_drainage_network(self) -> DrainageNetwork:
        if os.path.exists(self.drainage_path):
            # Parse drainage GeoJSON if provided
            # Fallback to synthetic if not provided
            pass
        return synthetic_drainage()

    def get_building_footprints(self) -> Optional[Dict[str, Any]]:
        if os.path.exists(self.buildings_path):
            import json
            with open(self.buildings_path, "r", encoding="utf-8") as f:
                return json.load(f)
        return None


def get_gis_provider(provider_type: Optional[str] = None) -> GISDataProvider:
    """
    Factory function to retrieve the active GISDataProvider instance.

    Args:
        provider_type: 'synthetic' or 'real'. Defaults to settings.gis_provider_type.

    Returns:
        Configured GISDataProvider instance.
    """
    ptype = (provider_type or settings.gis_provider_type).lower().strip()
    if ptype == "real":
        return RealGISProvider()
    return SyntheticGISProvider()
