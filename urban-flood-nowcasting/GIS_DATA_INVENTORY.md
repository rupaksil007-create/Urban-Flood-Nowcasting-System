# GIS Data Inventory Report
## Salt Lake Sector V, Kolkata Flood Nowcasting System

This inventory lists and details all raw, processed, and archived synthetic GIS datasets available for the Urban Flood Nowcasting System hackathon project.

All processed datasets have been projected to the local Coordinate Reference System: **EPSG:32645 (WGS 84 / UTM zone 45N)** to ensure accurate calculations of distance, area, slope, and velocity in meters.

---

### 1. Digital Elevation Model (DEM)
*   **File Path**: `D:\coding\GIS\data\processed\elevation\sector5_dem.tif` (Processed) / `D:\coding\GIS\data\raw\elevation\Copernicus_DSM_COG_10_N22_00_E088_00_DEM.tif` (Raw)
*   **File Type**: Raster (GeoTIFF)
*   **CRS**: `EPSG:32645` (WGS 84 / UTM zone 45N)
*   **Geographic Extent (Bounding Box)**:
    *   Left: `646592.85` m, Bottom: `2496282.85` m
    *   Right: `648193.39` m, Top: `2497942.66` m
*   **Resolution**: `29.64` meters x `29.64` meters
*   **Raster Dimensions**: `54` columns x `56` rows (1 band)
*   **NoData Value**: `None` (Internally uses standard float representations or mask)
*   **Suitability**:
    *   **DEM**: Yes. Highly suitable as the terrain base model for 2D surface routing, flow directions, slopes, and water accumulation calculations.
*   **Limitations**: At `30` meters resolution, it is a Digital Surface Model (DSM) representing building/canopy heights. It is too coarse to resolve street curbs, gutters, and micro-drainage features directly.

---

### 2. Road Network
*   **File Path**: `D:\coding\GIS\data\processed\osm\sector5_roads.gpkg` (layer: `roads`)
*   **File Type**: Vector (GeoPackage)
*   **CRS**: `EPSG:32645`
*   **Geographic Extent (Bounding Box)**:
    *   Min X: `646634.52` m, Min Y: `2496321.16` m
    *   Max X: `648125.39` m, Max Y: `2497920.19` m
*   **Number of Features**: `297` segments
*   **Geometry Type**: `MultiLineString`
*   **Important Attribute Fields**: `osm_id`, `name`, `highway`, `lanes`, `surface`, `bridge`, `tunnel`, `oneway`, `geometry`
*   **Suitability**:
    *   **Roads**: Yes. Essential for street-level routing and visualization of the real street network.
    *   **Drainage Network**: Can be used to align drainage pipes (which usually follow roads).
*   **Limitations**: Lacks detailed road width, cross-section profiles, or curb elevations.

---

### 3. Building Footprints
*   **File Path**: `D:\coding\GIS\data\processed\osm\sector5_buildings.gpkg` (layer: `buildings`)
*   **File Type**: Vector (GeoPackage)
*   **CRS**: `EPSG:32645`
*   **Geographic Extent (Bounding Box)**:
    *   Min X: `646645.92` m, Min Y: `2496373.74` m
    *   Max X: `648116.65` m, Max Y: `2497893.66` m
*   **Number of Features**: `312` buildings
*   **Geometry Type**: `MultiPolygon`
*   **Important Attribute Fields**: `osm_id`, `name`, `building`, `building:levels`, `addr:street`, `geometry`
*   **Suitability**:
    *   **Buildings**: Yes. Useful as a mask for surface runoff blockage or building footprint visualization.
    *   **Imperviousness**: Yes. Footprints represent 100% impervious surfaces.
*   **Limitations**: Lacks floor counts (for most entries), basement depth, or plinth elevations.

---

### 4. Land Cover (LULC)
*   **File Path**: `D:\coding\GIS\data\processed\landcover\sector5_landcover.tif`
*   **File Type**: Raster (GeoTIFF)
*   **CRS**: `EPSG:32645`
*   **Geographic Extent (Bounding Box)**:
    *   Left: `646612.82` m, Bottom: `2496305.57` m
    *   Right: `648162.82` m, Top: `2497945.57` m
*   **Resolution**: `10.0` meters x `10.0` meters
*   **Raster Dimensions**: `155` columns x `164` rows (1 band)
*   **NoData Value**: `0.0`
*   **Suitability**:
    *   **Land Cover / Imperviousness**: Yes. Spatially distributed Curve Number (CN) values derived from classification.
*   **Limitations**: 10m pixels average out sub-grid features (e.g. grass patches within concrete properties).

---

### 5. Water Bodies / Canals
*   **File Path**: `D:\coding\GIS\data\processed\osm\sector5_waterbodies.gpkg` (layer: `waterbodies`)
*   **File Type**: Vector (GeoPackage)
*   **CRS**: `EPSG:32645`
*   **Geographic Extent (Bounding Box)**: `[nan, nan, nan, nan]` (Empty)
*   **Number of Features**: `0` (Zero features intersect the administrative dry-land boundary of Sector V)
*   **Geometry Type**: None
*   **Important Attribute Fields**: `natural`, `water`, `osm_id`, `name`, `waterway`, `geometry`
*   **Suitability**:
    *   **Waterways**: Useful boundary receiving bodies (like the Kestopur Canal, which flows just north of the boundary but doesn't cross inside it).
*   **Limitations**: Empty inside the clipped dry-land study area.

---

### 6. Rainfall - CHIRPS (Daily)
*   **File Path**: `D:\coding\GIS\data\processed\rainfall\sector5_chirps.tif`
*   **File Type**: Raster (GeoTIFF)
*   **CRS**: `EPSG:32645`
*   **Geographic Extent (Bounding Box)**:
    *   Left: `643903.97` m, Bottom: `2494465.82` m
    *   Right: `649403.97` m, Top: `2499965.82` m
*   **Resolution**: `5500.0` meters x `5500.0` meters
*   **Raster Dimensions**: `1` column x `1` row (1 band)
*   **NoData Value**: `None`
*   **Suitability**:
    *   **Rainfall**: Coarse daily verification. The pixel value for July 25, 2024 is `14.55` mm/day.
*   **Limitations**: Extremely coarse; a single cell covers the entire study area and its surroundings. Cannot resolve convective cell structures.

---

### 7. Rainfall - NOAA CMORPH (Hourly)
*   **File Path**: `D:\coding\GIS\data\processed\rainfall\cmorph\sector5_cmorph.tif`
*   **File Type**: Raster (GeoTIFF, 24 bands representing 24 hourly steps on July 25, 2024)
*   **CRS**: `EPSG:32645`
*   **Geographic Extent (Bounding Box)**:
    *   Left: `602485.17` m, Bottom: `2436918.10` m
    *   Right: `710485.17` m, Top: `2544918.10` m
*   **Resolution**: `27000.0` meters x `27000.0` meters
*   **Raster Dimensions**: `4` columns x `4` rows (24 bands)
*   **NoData Value**: `-9999.0`
*   **Suitability**:
    *   **Rainfall**: Provides the temporal profile of a real historic storm event (24 hours) for simulation.
*   **Limitations**: Extremely coarse (27km scale). A single grid cell averages the entire Sector V township.

---

### 8. Study Area Boundary
*   **File Path**: `D:\coding\GIS\data\raw\study_area\saltlake_flood.gpkg` (layer: `study_area`)
*   **File Type**: Vector (GeoPackage)
*   **CRS**: `EPSG:32645`
*   **Geographic Extent (Bounding Box)**:
    *   Min X: `646629.69` m, Min Y: `2496317.34` m
    *   Max X: `648145.38` m, Max Y: `2497931.61` m
*   **Number of Features**: `1` polygon
*   **Geometry Type**: `Polygon`
*   **Suitability**: Bounding boundary mask.

---

### 9. Archived Drainage Network - Pipes (Synthetic/Mock)
*   **File Path**: `D:\coding\GIS\data\archive\synthetic\other\synthetic_pipes.gpkg` (layer: `pipes`)
*   **File Type**: Vector (GeoPackage)
*   **CRS**: `EPSG:32645`
*   **Geographic Extent (Bounding Box)**:
    *   Min X: `646634.52` m, Min Y: `2496321.16` m
    *   Max X: `648125.39` m, Max Y: `2497920.19` m
*   **Number of Features**: `297` lines
*   **Geometry Type**: `LineString`
*   **Important Attribute Fields**: `pipe_id`, `from_manhole`, `to_manhole`, `diameter_mm`, `length_m`, `slope`, `material`, `roughness_n`
*   **Suitability**:
    *   **Drainage Network (Edges)**: Yes. Used to validate network routing code, pipe flow capacities, and directed graph connections.
*   **Limitations**: Not real municipal pipe assets; artificially generated to parallel the road network.

---

### 10. Archived Drainage Network - Manholes (Synthetic/Mock)
*   **File Path**: `D:\coding\GIS\data\archive\synthetic\other\synthetic_manholes.gpkg` (layer: `manholes`)
*   **File Type**: Vector (GeoPackage)
*   **CRS**: `EPSG:32645`
*   **Geographic Extent (Bounding Box)**: Same as above.
*   **Number of Features**: `489` points
*   **Geometry Type**: `Point`
*   **Important Attribute Fields**: `manhole_id`, `ground_elevation`, `invert_elevation`, `depth_m`, `type`
*   **Suitability**:
    *   **Drainage Network (Nodes)**: Yes. Represents junctions, inlets, and outfall nodes in the routing model.
*   **Limitations**: Artificially generated; not real municipal point assets.

---

## Operational Summary
1.  **Terrain Model (DEM)**: **REAL** Copernicus GL0-30 data processed to `sector5_dem.tif`.
2.  **Street Network**: **REAL** OpenStreetMap data processed to `sector5_roads.gpkg`.
3.  **Building Footprints**: **REAL** OpenStreetMap data processed to `sector5_buildings.gpkg`.
4.  **Land Use / Cover**: **REAL** ESA WorldCover data processed to `sector5_landcover.tif`.
5.  **Storm Drainage**: **NOT ACQUIRED** (real stormwater sewerage network data is unavailable in the public domain for Kolkata Sector V). **SYNTHETIC FALLBACK** is active using archived mock networks `synthetic_pipes.gpkg` and `synthetic_manholes.gpkg`.
6.  **Precipitation Nowcasts**: **REAL** NOAA CMORPH hourly grids are available, but are too coarse (`27` km) to resolve street-level convective nowcasts.
