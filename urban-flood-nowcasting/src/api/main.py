from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from src.config.settings import settings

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

@app.get("/")
def read_root():
    return {
        "status": "online",
        "project": settings.project_name,
        "version": settings.version,
        "study_area": settings.study_area_name
    }

@app.get("/health")
def health_check():
    return {
        "status": "healthy",
        "hydrology_configured": True,
        "drainage_configured": True,
        "flood_model_configured": True,
        "routing_configured": True
    }
