import pytest
from fastapi.testclient import TestClient
from src.api.main import app
from src.config.settings import settings

client = TestClient(app)

def test_settings_load():
    """Verify that settings can be loaded and have valid values for Sector V."""
    assert settings.project_name == "Urban Flood Nowcasting System (SIH 2026)"
    assert settings.study_area_name == "Salt Lake Sector V, Kolkata"
    assert settings.min_lat < settings.max_lat
    assert settings.min_lon < settings.max_lon
    assert 22.0 < settings.min_lat < 23.0
    assert 88.0 < settings.min_lon < 89.0

def test_api_root():
    """Test the root endpoint of the API."""
    response = client.get("/")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "online"
    assert "project" in data
    assert data["study_area"] == "Salt Lake Sector V, Kolkata"

def test_api_health():
    """Test the health check endpoint."""
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "healthy"
    assert data["hydrology_configured"] is True
    assert data["flood_model_configured"] is True
