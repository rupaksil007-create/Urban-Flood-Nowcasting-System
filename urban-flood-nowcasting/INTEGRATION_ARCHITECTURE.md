# Integration Architecture Report
## Urban Flood Nowcasting System (UFNS)

This document maps the flow of spatial data, models, and API responses within the Urban Flood Nowcasting System, detailing the integration of real GIS data in place of synthetic mocks.

### System Architecture Flow

```mermaid
graph TD
    %% GIS Data Layer
    subgraph Real GIS Data [D:\coding\GIS]
        RealDEM["Copernicus DEM (sector5_dem.tif)"]
        RealRoads["OSM Streets (sector5_roads.gpkg)"]
        RealBuildings["OSM Buildings (sector5_buildings.gpkg)"]
        RealLandCover["ESA Land Cover (sector5_landcover.tif)"]
        ArchivedDrainage["Archived Drainage (synthetic_pipes.gpkg & synthetic_manholes.gpkg)"]
    end

    %% GIS Adapter Layer
    subgraph GIS Data Adapter [src.gis.provider / src.gis.loaders]
        Adapter["RealGISProvider / Loader Layer"]
        Fallback["SyntheticGISProvider (Fallback Mode)"]
    end

    %% Contract Layer
    subgraph Common GIS Data Contract [src.gis.models]
        StudyAreaContract["StudyArea Schema"]
        DEMGridContract["DEMGrid (2D numpy elevation)"]
        CurveNumberContract["CurveNumberGrid (LULC CN)"]
        RoadContract["RoadNetwork (vector segments)"]
        DrainageContract["DrainageNetwork (conduits & nodes)"]
    end

    %% Model Layer
    subgraph Models [Simulation Engine]
        CNCalculation["SCS-CN Hydrology Model"]
        SurfaceRouting["2D DEM Surface Routing (Manning's routing)"]
        DrainageRouting["1D Pipe Drainage Routing (directed-graph hydraulic conveyance)"]
        Coupler["SurfaceDrainageCoupler (Bidirectional 1D/2D Coupling)"]
    end

    %% API Layer
    subgraph FastAPI [src.api]
        Endpoints["/api/flood/current<br>/api/flood/simulate<br>/api/gis/info<br>/api/gis/roads<br>/api/gis/drainage"]
    end

    %% Frontend Layer
    subgraph Frontend Dashboard [web/dashboard]
        UI["Leaflet Web GIS Dashboard (Map, Hydrographs, KPI Cards)"]
    end

    %% Connections
    RealDEM --> Adapter
    RealRoads --> Adapter
    RealBuildings --> Adapter
    RealLandCover --> Adapter
    ArchivedDrainage --> Adapter

    Adapter -.->|If Loading Fails| Fallback
    Adapter --> StudyAreaContract
    Adapter --> DEMGridContract
    Adapter --> CurveNumberContract
    Adapter --> RoadContract
    Adapter --> DrainageContract

    StudyAreaContract --> CNCalculation
    CurveNumberContract --> CNCalculation
    
    DEMGridContract --> SurfaceRouting
    RoadContract --> SurfaceRouting
    
    DrainageContract --> DrainageRouting

    CNCalculation --> Coupler
    SurfaceRouting --> Coupler
    DrainageRouting --> Coupler

    Coupler --> Endpoints
    Endpoints --> UI
```

---

### Core Components & Data Pathways

#### 1. Real GIS Data
*   **Copernicus DEM**: 30m terrain grid. Serves as the active topography for overland flow routing.
*   **OSM Roads**: Vector road centerlines. Normalizes and represents the street network.
*   **OSM Buildings**: Footprints representing urban structure blockage and impervious fraction.
*   **ESA Land Cover**: 10m land cover grid used to derive spatially distributed curve numbers.
*   **Archived Drainage**: Fallback 1D pipe network, as real sub-surface municipal sewerage graphs are not publicly available.

#### 2. GIS Data Adapter / Loaders (`src/gis/provider.py`)
*   Decrypts GIS data file structures (GeoPackages and GeoTIFFs) using `rasterio` and `geopandas`.
*   Reprojects, clips, and transforms raw GIS properties into standard Pydantic models.
*   Includes automated fallback handling that detects missing files or import failures and switches to synthetic backup data while reporting the fallback reason.

#### 3. Common GIS Data Contract (`src/gis/models.py`)
*   Pydantic classes (`StudyArea`, `DEMGrid`, `CurveNumberGrid`, `RoadNetwork`, `DrainageNetwork`, `GISDataset`) enforce spatial data types and dimensions.
*   Decouples the simulator from file formats. The simulation engine only consumes NumPy grids and clean Python lists.

#### 4. Hydrology & Flood Models (`src/hydrology/` & `src/flood/`)
*   **SCS-CN Hydrology Model**: Converts rainfall depth into direct runoff depth using the spatially distributed Curve Number grid (derived from ESA Land Cover).
*   **2D Surface Flow Model**: Routes runoff over the terrain using hydraulic head gradients ($H = z + h$) and Manning's kinematic equation.
*   **1D Drainage Network Model**: Captures surface water at inlets, routes it through the sewer pipe graph, detects bottlenecks, and surcharges back onto the street when capacity is exceeded.
*   **Coupler**: Manages the bidirectional interaction of the 1D and 2D models at each timestep.

#### 5. FastAPI Endpoints & Frontend Dashboard
*   Exposes simulated grid depths, risk levels, road networks, and drainage paths.
*   The Leaflet map consumes the real GIS GeoJSON layers and overlays the 2D flood depth grid.
