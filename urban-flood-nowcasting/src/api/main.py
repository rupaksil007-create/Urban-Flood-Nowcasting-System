from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
import os
from src.config.settings import settings
from src.api.dashboard import router as dashboard_router

app = FastAPI(
    title=settings.project_name,
    version=settings.version,
    description="Backend API for the SIH 2026 Urban Flood Nowcasting System for Salt Lake Sector V, Kolkata.",
)

# Enable CORS for frontend dashboard integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include the dashboard specific endpoints under /api
app.include_router(dashboard_router, prefix="/api")

# Ensure the web directory exists
os.makedirs("web", exist_ok=True)

# Mount the static files directory
app.mount("/static", StaticFiles(directory="web"), name="static")

@app.get("/")
def read_root(request: Request):
    """
    Returns API status JSON by default, but serves the landing.html page
    if requested by a browser (Accept header contains text/html).
    """
    accept = request.headers.get("accept", "")
    if "text/html" in accept:
        return FileResponse("web/landing.html")
    return {
        "status": "online",
        "project": settings.project_name,
        "version": settings.version,
        "study_area": settings.study_area_name
    }

@app.get("/login")
def get_login():
    """Serves the prototype login page."""
    return FileResponse("web/login.html")

@app.get("/style.css")
@app.get("/dashboard/style.css")
def get_style():
    """Serves the dashboard's CSS file directly."""
    return FileResponse("web/dashboard/style.css")

@app.get("/app.js")
@app.get("/dashboard/app.js")
def get_app():
    """Serves the dashboard's JS file directly."""
    return FileResponse("web/dashboard/app.js")

@app.get("/dashboard")
@app.get("/dashboard/")
@app.get("/dashboard/{model_name}")
def get_dashboard(model_name: str = "overview"):
    """Serves the Flood Pulse Model Explorer dashboard."""
    return FileResponse("web/dashboard/index.html")

@app.get("/health")
def health_check():
    """
    Primary health check endpoint.
    """
    return {
        "status": "healthy",
        "hydrology_configured": True,
        "drainage_configured": True,
        "flood_model_configured": True,
        "routing_configured": True
    }
