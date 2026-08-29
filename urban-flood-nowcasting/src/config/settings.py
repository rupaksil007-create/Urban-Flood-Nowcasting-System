import os
from pydantic_settings import BaseSettings, SettingsConfigDict
from pydantic import Field

class Settings(BaseSettings):
    """
    Project settings and parameters for the Urban Flood Nowcasting System.
    Target Study Area: Salt Lake Sector V, Kolkata, West Bengal, India.
    """
    # Project Info
    project_name: str = "Urban Flood Nowcasting System (SIH 2026)"
    version: str = "0.1.0"
    
    # Study Area Geography (Salt Lake Sector V bounds in WGS84)
    # Latitude: 22.5650 to 22.5850 N
    # Longitude: 88.4200 to 88.4450 E
    study_area_name: str = "Salt Lake Sector V, Kolkata"
    min_lat: float = 22.5650
    max_lat: float = 22.5850
    min_lon: float = 88.4200
    max_lon: float = 88.4450
    
    # Local Hydrology/Drainage defaults
    # Salt Lake Sector V drains primarily into the Kestopur Canal to the north
    # and the East Kolkata Wetlands (EKW) to the east.
    outfall_kestopur_lat: float = 22.5835
    outfall_kestopur_lon: float = 88.4350
    
    # Infiltration parameter default (SCS Curve Number)
    # Sector V is highly urbanized/impervious (commercial concrete), hence high CN
    default_curve_number: float = Field(default=92.0, description="Runoff Curve Number for heavily built-up urban space")
    
    # Nowcast settings
    nowcast_horizon_minutes: int = Field(default=60, description="Nowcasting duration in minutes")
    temporal_resolution_minutes: int = Field(default=5, description="Time step size for rainfall and simulation")
    
    # Risk Classification Thresholds (depth in centimetres)
    # SAFE: <= safe_cm
    # WATCH / LOW: (safe_cm, watch_cm]
    # HIGH / FLOOD RISK: (watch_cm, high_cm]
    # SEVERE: > high_cm
    risk_threshold_safe_cm: float = Field(default=2.0, description="Safe water depth threshold in cm")
    risk_threshold_watch_cm: float = Field(default=10.0, description="Watch / low risk water depth threshold in cm")
    risk_threshold_high_cm: float = Field(default=25.0, description="High / severe risk water depth threshold in cm")
    
    # GIS Provider Settings
    gis_provider_type: str = Field(default="synthetic", description="Active GIS data provider: 'synthetic' or 'real'")
    gis_data_root: str = Field(default="D:\\coding\\GIS", description="Root directory of the real GIS datasets")
    real_dem_filename: str = Field(default="data/processed/elevation/sector5_dem.tif", description="Real DEM GeoTIFF path relative to gis_data_root")
    real_roads_filename: str = Field(default="data/processed/osm/sector5_roads.gpkg", description="Real Roads GPKG path relative to gis_data_root")
    real_drainage_pipes_filename: str = Field(default="data/archive/synthetic/other/synthetic_pipes.gpkg", description="Drainage pipes GPKG path relative to gis_data_root")
    real_drainage_manholes_filename: str = Field(default="data/archive/synthetic/other/synthetic_manholes.gpkg", description="Drainage manholes GPKG path relative to gis_data_root")
    real_buildings_filename: str = Field(default="data/processed/osm/sector5_buildings.gpkg", description="Real Buildings GPKG path relative to gis_data_root")
    real_landcover_filename: str = Field(default="data/processed/landcover/sector5_landcover.tif", description="Real Land Cover GeoTIFF path relative to gis_data_root")
    
    # File Paths
    data_dir: str = os.path.abspath(os.path.join(os.path.dirname(__file__), "../../data"))
    
    model_config = SettingsConfigDict(
        env_prefix="UFNS_",
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

settings = Settings()
