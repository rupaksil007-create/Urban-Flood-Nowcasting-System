# Urban Flood Nowcasting System (SIH 2026 Backend/Model)

An advanced real-time hydrology, hydraulics, and routing engine tailored for urban flood simulation and evacuation management.

## 📍 Target Study Area
* **Location:** Salt Lake Sector V, Kolkata, West Bengal, India.
* **Geographical Scope:** Roughly bounded by 22.5650°N to 22.5850°N latitude and 88.4200°E to 88.4450°E longitude.
* **Hydrological Context:**
  * **High Imperviousness:** Sector V is Kolkata's IT hub, featuring high concrete coverage and minimal natural infiltration.
  * **Outfall Dynamics:** Major runoff drains into the **Kestopur Canal** to the north and the ecological buffer zones of the **East Kolkata Wetlands (EKW)** to the east.
  * **Tidal Influence:** Vulnerable to "tide lock" events, where high tides in local river systems block canal drainage outfalls, compounding waterlogging.

---

## 🏗️ Architecture & Directory Structure

```text
urban-flood-nowcasting/
│
├── data/                      # Data files (ignored by Git, except .gitkeep files)
│   ├── raw/                   # Unprocessed GIS datasets (DEM, drainage networks, land-use)
│   ├── processed/             # Cleaned rasters, vectorized shapefiles, and spatial DB caches
│   └── sample/                # Standardized test/sample inputs for validation
│
├── notebooks/                 # Jupyter Notebooks for EDA, hydrology calculations, and visualization
│
├── src/                       # Main Python source package
│   ├── config/                # Environment configuration, modeling parameters, and global bounds
│   ├── rainfall/              # Radar/satellite nowcasting inputs, IDF curves, and storm generation
│   ├── hydrology/             # SCS-CN/Green-Ampt infiltration engines, runoff excess calculators
│   ├── drainage/              # 1D drainage hydraulics for underground pipes, culverts, and manholes
│   ├── flood/                 # 2D overland inundation solvers, water depth estimators
│   ├── routing/               # Safe evacuation routing using dynamically weighted road graphs
│   ├── api/                   # FastAPI-based REST endpoints for frontend dashboard integration
│   ├── utils/                 # GIS loading utility scripts, projections, coordinate transforms
│   └── health_check.py        # Project environment and dependency sanity verification script
│
├── tests/                     # Automated pytest testing suite
│   ├── test_health.py         # Verification of API endpoints and config parameters
│   └── __init__.py
│
├── .gitignore                 # Excludes Python caches, local variables, and large data files
├── README.md                  # System overview and architecture guide (this file)
└── requirements.txt           # Python application dependencies
```

---

## 🛠️ Getting Started

### 1. Prerequisites
Ensure you have **Python 3.11+** installed. You can check your version using:
```bash
python --version
```

### 2. Set Up Virtual Environment
Initialize a clean Python virtual environment inside the `urban-flood-nowcasting/` directory:
```bash
# Navigate to the project directory
cd "urban-flood-nowcasting"

# Create a virtual environment
python -m venv venv

# Activate the virtual environment
# On Windows PowerShell:
.\venv\Scripts\Activate.ps1
# On Windows CMD:
.\venv\Scripts\activate.bat
# On Linux/macOS:
source venv/bin/activate
```

### 3. Install Dependencies
Install all the required scientific, geospatial, API, and testing packages:
```bash
pip install -r requirements.txt
```

---

## 🚀 Running Verification & Tests

We have provided two verification layers: a quick system configuration test (`health_check.py`) and a standard integration testing suite (`pytest`).

### Running the Health Check Script
The health check script verifies your environment setup, Python version, dependencies, directory structure, and configuration loader.
```bash
python src/health_check.py
```
*Expected Output:*
```text
============================================================
      Urban Flood Nowcasting System - Health Check
============================================================
[*] Checking Python version: 3.11.x... OK
[*] Verifying workspace folder structure...
  - data/raw                  : OK
  - data/processed            : OK
  - data/sample               : OK
  ...
[*] Verifying settings loading...
  - Settings successfully loaded.
  - Project Name    : Urban Flood Nowcasting System (SIH 2026)
  - Study Area      : Salt Lake Sector V, Kolkata
  ...
[*] Verifying library dependencies...
  - numpy        (Numerical Computing): Detected 1.24.x -> OK
  - geopandas    (GIS Data Handling)  : Detected 0.13.x -> OK
  ...
============================================================
 HEALTH CHECK: PASSED 
Project backend structure is correctly initialized and ready.
```

### Running Automated Tests
Run unit and integration tests to verify the REST API server endpoints and configurations:
```bash
pytest -v
```

---

## 🤝 Collaborative GIS Integration Workflow
* **GIS Teammate:** Prepares the raw Digital Elevation Models (DEMs), land-use rasters, and sewer network shapefiles and deposits them in `data/raw/` (e.g. as `.geojson` or `.tif`).
* **Simulation/Backend Developer (You):** Reads the processed geospatial datasets via `src/utils/` modules, executes the model chain (Rainfall ➔ Hydrology ➔ Drainage ➔ Flood Inundation ➔ Routing), and serves the resulting hazard maps and route weights via the `src/api/` FastAPI server to the frontend dashboard.
