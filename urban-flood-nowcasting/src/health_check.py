#!/usr/bin/env object
"""
Health check script for the Urban Flood Nowcasting System (SIH 2026).
Verifies Python version, imports required scientific and GIS libraries, 
checks the folder structure, and prints configuration specs.
"""

import sys
import os
import importlib

# 1. Verify Python Version (3.11+)
REQUIRED_PYTHON = (3, 11)

def check_python_version():
    current_version = sys.version_info
    print(f"[*] Checking Python version: {sys.version.split()[0]}... ", end="")
    if current_version < REQUIRED_PYTHON:
        print("\n[!] ERROR: Python 3.11+ is required.")
        return False
    print("OK")
    return True

# 2. Verify Key Package Imports
REQUIRED_PACKAGES = [
    ("numpy", "Numerical Computing"),
    ("pandas", "Data Analysis"),
    ("scipy", "Scientific Computing"),
    ("shapely", "Geometric Operations"),
    ("geopandas", "GIS Data Handling"),
    ("rasterio", "Raster/DEM Handling"),
    ("pydantic", "Data Validation"),
    ("fastapi", "REST API Development"),
    ("uvicorn", "Web Server"),
]

def check_imports():
    print("[*] Verifying library dependencies...")
    all_passed = True
    for package_name, desc in REQUIRED_PACKAGES:
        try:
            mod = importlib.import_module(package_name)
            version = getattr(mod, "__version__", "unknown version")
            print(f"  - {package_name:<12} ({desc:<22}): Detected {version} -> OK")
        except ImportError as e:
            print(f"  - {package_name:<12} ({desc:<22}): NOT FOUND -> FAIL ({e})")
            all_passed = False
    return all_passed

# 3. Check Folder Structure
REQUIRED_FOLDERS = [
    "data/raw",
    "data/processed",
    "data/sample",
    "src/config",
    "src/rainfall",
    "src/hydrology",
    "src/drainage",
    "src/flood",
    "src/routing",
    "src/api",
    "src/utils",
    "tests",
    "notebooks"
]

def check_folder_structure():
    print("[*] Verifying workspace folder structure...")
    base_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
    all_passed = True
    for relative_path in REQUIRED_FOLDERS:
        full_path = os.path.join(base_dir, relative_path.replace("/", os.sep))
        exists = os.path.isdir(full_path)
        status = "OK" if exists else "MISSING"
        print(f"  - {relative_path:<25} : {status}")
        if not exists:
            all_passed = False
    return all_passed

# 4. Verify Project Configuration Imports
def check_config():
    print("[*] Verifying settings loading...")
    try:
        # Add project root to sys.path to resolve 'src' imports
        project_root = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
        if project_root not in sys.path:
            sys.path.insert(0, project_root)
            
        from src.config.settings import settings
        print("  - Settings successfully loaded.")
        print(f"  - Project Name    : {settings.project_name}")
        print(f"  - Study Area      : {settings.study_area_name}")
        print(f"  - Lat Bounds      : [{settings.min_lat}, {settings.max_lat}]")
        print(f"  - Lon Bounds      : [{settings.min_lon}, {settings.max_lon}]")
        print(f"  - Outfall Location: Kestopur Canal ({settings.outfall_kestopur_lat}, {settings.outfall_kestopur_lon})")
        print(f"  - Default SCS CN  : {settings.default_curve_number}")
        return True
    except Exception as e:
        print(f"  - Failed to load settings: {e}")
        return False

def main():
    print("=" * 60)
    print("      Urban Flood Nowcasting System - Health Check")
    print("=" * 60)
    
    python_ok = check_python_version()
    folders_ok = check_folder_structure()
    config_ok = check_config()
    imports_ok = check_imports()
    
    print("=" * 60)
    if python_ok and folders_ok and config_ok and imports_ok:
        print(" HEALTH CHECK: PASSED ")
        print("Project backend structure is correctly initialized and ready.")
        sys.exit(0)
    else:
        print(" HEALTH CHECK: FAILED ")
        print("Please review the missing dependencies or files listed above.")
        sys.exit(1)

if __name__ == "__main__":
    main()
