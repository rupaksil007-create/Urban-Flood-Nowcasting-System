"""
Tests for Flood Pulse Model Explorer frontend integration and API routes.
"""

from fastapi.testclient import TestClient
from src.api.main import app

client = TestClient(app)


def test_landing_page_serves_html():
    response = client.get("/", headers={"accept": "text/html"})
    assert response.status_code == 200
    assert "Flood Pulse" in response.text


def test_login_page_serves_html():
    response = client.get("/login")
    assert response.status_code == 200
    assert "Login" in response.text or "Flood Pulse" in response.text


def test_dashboard_model_routes():
    """Verify all model navigation routes serve the dashboard HTML without error."""
    routes = [
        "/dashboard",
        "/dashboard/",
        "/dashboard/overview",
        "/dashboard/flood",
        "/dashboard/dem",
        "/dashboard/drainage",
        "/dashboard/hydraulics",
        "/dashboard/decision-support",
    ]
    for route in routes:
        response = client.get(route)
        assert response.status_code == 200
        assert "Flood Pulse" in response.text
        assert "model-switcher-bar" in response.text


def test_css_and_js_served():
    css_res = client.get("/dashboard/style.css")
    assert css_res.status_code == 200
    assert "model-tab-btn" in css_res.text

    js_res = client.get("/dashboard/app.js")
    assert js_res.status_code == 200
    assert "MODEL_DETAILS" in js_res.text


def test_gis_dem_api():
    response = client.get("/api/gis/dem")
    assert response.status_code == 200
    data = response.json()
    assert "elevation_grid" in data
    assert "n_rows" in data
    assert "n_cols" in data
    assert "min_elevation_m" in data
    assert "max_elevation_m" in data
    assert "bounds" in data


def test_hydraulics_summary_api():
    response = client.get("/api/hydraulics/summary?rainfall_mm_hr=45.0&forecast_minutes=60")
    assert response.status_code == 200
    data = response.json()
    assert "total_inflow_m3_s" in data
    assert "total_conveyed_m3_s" in data
    assert "total_surcharge_m3_s" in data
    assert "total_pipe_capacity_m3_s" in data
    assert "total_pipes" in data
    assert "total_nodes" in data
