"""
GIS Data Provider Architecture for Urban Flood Nowcasting System.

This module establishes the adapter layer between raw GIS sources (synthetic generators,
GeoTIFF rasters, GeoPackage layers) and the hydrological/hydraulic simulation engines.
"""

from __future__ import annotations

import os
import logging
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List

import numpy as np
import rasterio
from rasterio.enums import Resampling
import geopandas as gpd
from pyproj import Transformer
import json

from src.config.settings import settings
from src.gis.models import (
    StudyArea,
    DEMGrid,
    CurveNumberGrid,
    RoadNetwork,
    RoadSegment,
    DrainageNetwork,
    DrainageNode,
    DrainageEdge,
    GISDataset,
)
from src.gis.synthetic import (
    synthetic_study_area,
    synthetic_dem,
    synthetic_cn_grid,
    synthetic_roads,
    synthetic_drainage,
)

logger = logging.getLogger("UFNS")

# Global tracking of fallback status and reasons
gis_status = "REAL DATA"
gis_fallback_reason = ""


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
    Loads real GIS data (GeoTIFF DEM, GeoPackage layers) from the configured data directory.
    Projected coordinates in EPSG:32645 are normalized into standard EPSG:4326 contracts.
    """

    def __init__(
        self,
        data_dir: Optional[str] = None,
        dem_filename: Optional[str] = None,
        roads_filename: Optional[str] = None,
        buildings_filename: Optional[str] = None,
        landcover_filename: Optional[str] = None,
        drainage_pipes_filename: Optional[str] = None,
        drainage_manholes_filename: Optional[str] = None,
    ):
        self.data_root = data_dir or settings.gis_data_root
        self._dem_filename = dem_filename or settings.real_dem_filename
        self._roads_filename = roads_filename or settings.real_roads_filename
        self._buildings_filename = buildings_filename or settings.real_buildings_filename
        self._landcover_filename = landcover_filename or settings.real_landcover_filename
        self._drainage_pipes_filename = drainage_pipes_filename or settings.real_drainage_pipes_filename
        self._drainage_manholes_filename = drainage_manholes_filename or settings.real_drainage_manholes_filename

    @property
    def dem_path(self) -> str:
        return os.path.join(self.data_root, self._dem_filename)

    @property
    def roads_path(self) -> str:
        return os.path.join(self.data_root, self._roads_filename)

    @property
    def buildings_path(self) -> str:
        return os.path.join(self.data_root, self._buildings_filename)

    @property
    def landcover_path(self) -> str:
        return os.path.join(self.data_root, self._landcover_filename)

    @property
    def drainage_pipes_path(self) -> str:
        return os.path.join(self.data_root, self._drainage_pipes_filename)

    @property
    def drainage_manholes_path(self) -> str:
        return os.path.join(self.data_root, self._drainage_manholes_filename)

    def validate_datasets(self) -> None:
        """
        Validates the existence and readability of the datasets.
        Raises descriptive FileNotFoundError or validation errors on failure.
        """
        if not os.path.exists(self.data_root):
            raise FileNotFoundError(f"GIS data root directory not found at: {self.data_root}")
        if not os.path.exists(self.dem_path):
            raise FileNotFoundError(f"DEM GeoTIFF not found at: {self.dem_path}")
        if not os.path.exists(self.landcover_path):
            raise FileNotFoundError(f"Land Cover GeoTIFF not found at: {self.landcover_path}")
        if not os.path.exists(self.roads_path):
            raise FileNotFoundError(f"Roads GeoPackage not found at: {self.roads_path}")
        if not os.path.exists(self.buildings_path):
            raise FileNotFoundError(f"Buildings GeoPackage not found at: {self.buildings_path}")
        if not os.path.exists(self.drainage_pipes_path):
            raise FileNotFoundError(f"Drainage pipes GeoPackage not found at: {self.drainage_pipes_path}")
        if not os.path.exists(self.drainage_manholes_path):
            raise FileNotFoundError(f"Drainage manholes GeoPackage not found at: {self.drainage_manholes_path}")

        # Check if we can open DEM
        with rasterio.open(self.dem_path) as src:
            _ = src.res

    def get_study_area(self) -> StudyArea:
        """
        Extracts study area boundaries in EPSG:4326 by converting the DEM projected bounds.
        """
        with rasterio.open(self.dem_path) as src:
            bounds = src.bounds
            crs_str = str(src.crs or "EPSG:32645")

        if crs_str != "EPSG:4326":
            # Project UTM bounds to WGS84
            transformer = Transformer.from_crs(crs_str, "EPSG:4326", always_xy=True)
            min_lon, min_lat = transformer.transform(bounds.left, bounds.bottom)
            max_lon, max_lat = transformer.transform(bounds.right, bounds.top)
        else:
            min_lon, min_lat = bounds.left, bounds.bottom
            max_lon, max_lat = bounds.right, bounds.top

        return StudyArea(
            name=settings.study_area_name,
            crs="EPSG:4326",
            min_lat=float(min_lat),
            max_lat=float(max_lat),
            min_lon=float(min_lon),
            max_lon=float(max_lon),
        )

    def get_dem(self) -> DEMGrid:
        """
        Reads Copernicus DEM, handles NoData cells, and extracts grid metadata.
        """
        if not os.path.exists(self.dem_path):
            raise FileNotFoundError(f"Real DEM file not found at: {self.dem_path}")

        with rasterio.open(self.dem_path) as src:
            elev = src.read(1).astype(np.float64)
            # Handle NoData cells
            if src.nodata is not None:
                elev[elev == src.nodata] = np.nan
            # Clean NaN values by substituting with median of valid cells
            valid_mask = ~np.isnan(elev)
            if np.any(valid_mask):
                median_elev = float(np.nanmedian(elev))
                elev = np.nan_to_num(elev, nan=median_elev)
            else:
                elev = np.nan_to_num(elev, nan=4.5)  # Fallback to standard Sector V plain elevation

            cell_size_m = abs(src.transform.a)
            n_rows, n_cols = elev.shape

        study = self.get_study_area()

        return DEMGrid(
            study_area=study,
            n_rows=n_rows,
            n_cols=n_cols,
            cell_size_m=float(cell_size_m),
            elevation_values=elev.tolist(),
            data_source=f"REAL GIS DEM ({os.path.basename(self.dem_path)})",
        )

    def get_curve_number_grid(self) -> CurveNumberGrid:
        """
        Loads the ESA WorldCover raster, resamples it to match the DEM shape, and
        maps classes to Curve Numbers using a standard LULC mapping for Sector V.
        """
        dem = self.get_dem()

        # Map LULC classes to Curve Numbers
        # 10: Trees, 30: Grassland, 50: Built-up (impervious), 80: Open water, 90: Wetland
        LULC_CN_MAP = {
            10: 60.0,   # Trees
            30: 74.0,   # Grassland / open park spaces
            50: 95.0,   # Built-up (dense commercial concrete)
            80: 98.0,   # Open water bodies / canals
            90: 80.0,   # Herbaceous wetland
        }

        try:
            with rasterio.open(self.landcover_path) as src:
                # Resample nearest-neighbor directly into the shape of DEM grid
                lc_data = src.read(
                    1,
                    out_shape=(dem.n_rows, dem.n_cols),
                    resampling=Resampling.nearest
                )
            
            # Vectorized mapping of classes to CN values
            cn_func = np.vectorize(lambda x: LULC_CN_MAP.get(int(x), settings.default_curve_number))
            cn_arr = cn_func(lc_data).astype(np.float64)
            data_src = f"ESA WorldCover ({os.path.basename(self.landcover_path)}) resampled to DEM"
        except Exception as e:
            logger.warning(f"Failed to load land cover, using default uniform Curve Number. Error: {e}")
            cn_arr = np.full((dem.n_rows, dem.n_cols), settings.default_curve_number, dtype=np.float64)
            data_src = f"UNIFORM DEFAULT Curve Number {settings.default_curve_number}"

        return CurveNumberGrid(
            study_area=dem.study_area,
            n_rows=dem.n_rows,
            n_cols=dem.n_cols,
            cell_size_m=dem.cell_size_m,
            cn_values=cn_arr.tolist(),
            data_source=data_src,
        )

    def get_road_network(self) -> RoadNetwork:
        """
        Loads street network centerlines from the GeoPackage, reprojects it to EPSG:4326,
        and computes lengths in meters from projected coordinate geometries.
        """
        # Read from GeoPackage roads layer
        gdf = gpd.read_file(self.roads_path, layer="roads")
        
        # Calculate length in meters directly from the projected CRS (EPSG:32645)
        gdf["length_m"] = gdf.geometry.length

        # Convert to EPSG:4326 for Leaflet compatibility
        gdf_4326 = gdf.to_crs("EPSG:4326")

        segments = []
        for idx, row in gdf_4326.iterrows():
            geom = row.geometry
            if geom.is_empty:
                continue

            # Handle MultiLineString or LineString
            if geom.geom_type == "MultiLineString":
                # Take the longest component line string
                line = max(geom.geoms, key=lambda l: l.length)
            elif geom.geom_type == "LineString":
                line = geom
            else:
                continue

            coords = list(line.coords)
            if len(coords) < 2:
                continue

            start_lon, start_lat = coords[0][:2]
            end_lon, end_lat = coords[-1][:2]

            road_name = row.get("name")
            if not road_name or str(road_name) == "nan":
                road_name = f"Street ({row.get('highway', 'road')})"

            segments.append(
                RoadSegment(
                    road_id=str(row.get("osm_id", f"RD-{idx:04d}")),
                    start_lat=float(start_lat),
                    start_lon=float(start_lon),
                    end_lat=float(end_lat),
                    end_lon=float(end_lon),
                    road_name=str(road_name),
                    length_m=max(5.0, float(row["length_m"])),
                )
            )

        return RoadNetwork(
            study_area=self.get_study_area(),
            segments=segments,
            data_source=f"OSM Roads ({os.path.basename(self.roads_path)})",
        )

    def get_drainage_network(self) -> DrainageNetwork:
        """
        Loads the archived synthetic drainage pipes and manholes GeoPackage files,
        reprojects coordinate points, estimates pipe capacities using Manning's equation,
        and returns a standard DrainageNetwork contract.
        """
        # Load manholes (nodes)
        gdf_nodes = gpd.read_file(self.drainage_manholes_path, layer="manholes")
        gdf_nodes_4326 = gdf_nodes.to_crs("EPSG:4326")

        nodes = []
        for idx, row in gdf_nodes_4326.iterrows():
            geom = row.geometry
            if geom.is_empty:
                continue
            nodes.append(
                DrainageNode(
                    node_id=str(row["manhole_id"]),
                    latitude=float(geom.y),
                    longitude=float(geom.x),
                    elevation_m=float(row["invert_elevation"]),
                    capacity_m3_s=2.0,  # Constant inlet intake threshold capacity
                )
            )

        # Load pipes (edges)
        gdf_edges = gpd.read_file(self.drainage_pipes_path, layer="pipes")
        edges = []
        for idx, row in gdf_edges.iterrows():
            diam_m = float(row["diameter_mm"]) / 1000.0
            slope = float(row["slope"])
            if slope <= 0:
                slope = 0.001  # Safe non-zero floor for Manning's formula

            rough = float(row.get("roughness_n", 0.013))

            # Gravity full-pipe flow capacity Q = (1/n) * A * R^(2/3) * S^(1/2)
            area = np.pi * (diam_m ** 2) / 4.0
            r_hyd = diam_m / 4.0
            capacity = (1.0 / rough) * area * (r_hyd ** (2.0 / 3.0)) * np.sqrt(slope)

            edges.append(
                DrainageEdge(
                    edge_id=str(row["pipe_id"]),
                    from_node=str(row["from_manhole"]),
                    to_node=str(row["to_manhole"]),
                    length_m=float(row["length_m"]),
                    diameter_m=diam_m,
                    capacity_m3_s=float(capacity),
                )
            )

        return DrainageNetwork(
            study_area=self.get_study_area(),
            nodes=nodes,
            edges=edges,
            data_source=f"Archived Drainage Network (Pipes: {os.path.basename(self.drainage_pipes_path)})",
        )

    def get_building_footprints(self) -> Optional[Dict[str, Any]]:
        """
        Loads OSM building footprints and returns them as a WGS84 GeoJSON dictionary.
        """
        if not os.path.exists(self.buildings_path):
            return None
        try:
            gdf = gpd.read_file(self.buildings_path, layer="buildings")
            gdf_4326 = gdf.to_crs("EPSG:4326")
            return json.loads(gdf_4326.to_json())
        except Exception as e:
            logger.error(f"Failed to load building footprints. Error: {e}")
            return None


def get_gis_provider(provider_type: Optional[str] = None) -> GISDataProvider:
    """
    Factory function to retrieve the active GISDataProvider instance.
    Includes validation check and automated fallback to SyntheticGISProvider.
    """
    global gis_status, gis_fallback_reason
    
    if provider_type is not None:
        ptype = provider_type.lower().strip()
    else:
        # Detect if we are running unit tests
        import sys
        is_testing = "pytest" in sys.modules or "unittest" in sys.modules
        if is_testing:
            ptype = settings.gis_provider_type.lower().strip()
        else:
            # Production preferences: automatically prefer real GIS data if present
            ptype = "real"
    
    if ptype == "real":
        provider = RealGISProvider()
        try:
            provider.validate_datasets()
            gis_status = "REAL DATA"
            gis_fallback_reason = ""
            return provider
        except Exception as exc:
            reason = str(exc)
            logger.error(f"Real GIS Provider validation failed. Falling back to Synthetic. Reason: {reason}")
            gis_status = "SYNTHETIC FALLBACK"
            gis_fallback_reason = reason
            return SyntheticGISProvider()
    else:
        gis_status = "SYNTHETIC"
        gis_fallback_reason = ""
        return SyntheticGISProvider()
