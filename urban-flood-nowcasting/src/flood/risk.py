"""
Flood Risk Classification Module for FLOOD PULSE.

Provides transparent, deterministic classification of standing water depths
into emergency management risk tiers based on thresholds configured in settings.py.

=============================================================================
RISK TIERS & THRESHOLDS:
=============================================================================
- SAFE     (0.0 to 2.0 cm)   : Minor surface wetting; normal vehicular and pedestrian movement.
- WATCH    (2.1 to 10.0 cm)  : Shallow curb/puddle accumulation; pedestrian caution advised.
- HIGH     (10.1 to 25.0 cm) : Waterlogging over road surface; small vehicle stall risk; low-lying property ingress risk.
- SEVERE   (> 25.0 cm)       : Severe inundation; road impassable for standard vehicles; critical safety hazard.
=============================================================================
"""

from typing import Dict, Any, List
import numpy as np
from src.config.settings import settings


RISK_CLASSES = ["SAFE", "WATCH", "HIGH", "SEVERE"]

RISK_METADATA = {
    "SAFE": {
        "label": "Safe (0–2 cm)",
        "color": "#2b8a3e",
        "description": "Negligible flooding, roads and sidewalks clear.",
    },
    "WATCH": {
        "label": "Watch (2–10 cm)",
        "color": "#f59f00",
        "description": "Minor curb waterlogging, caution advised.",
    },
    "HIGH": {
        "label": "Flood Risk (10–25 cm)",
        "color": "#e8590c",
        "description": "Substantial water accumulation, traffic slowdown, water ingress risk.",
    },
    "SEVERE": {
        "label": "Severe Flood Risk (>25 cm)",
        "color": "#c92a2a",
        "description": "Severe road submergence, emergency response required.",
    },
}


def classify_depth(
    depth_cm: float,
    safe_threshold_cm: float = None,
    watch_threshold_cm: float = None,
    high_threshold_cm: float = None,
) -> str:
    """
    Classifies a single water depth value (in cm) into a risk tier.

    Args:
        depth_cm: Water depth in centimetres.
        safe_threshold_cm: Optional override for safe threshold (defaults to settings.risk_threshold_safe_cm).
        watch_threshold_cm: Optional override for watch threshold (defaults to settings.risk_threshold_watch_cm).
        high_threshold_cm: Optional override for high threshold (defaults to settings.risk_threshold_high_cm).

    Returns:
        One of 'SAFE', 'WATCH', 'HIGH', 'SEVERE'.
    """
    safe_th = safe_threshold_cm if safe_threshold_cm is not None else settings.risk_threshold_safe_cm
    watch_th = watch_threshold_cm if watch_threshold_cm is not None else settings.risk_threshold_watch_cm
    high_th = high_threshold_cm if high_threshold_cm is not None else settings.risk_threshold_high_cm

    if depth_cm <= safe_th:
        return "SAFE"
    elif depth_cm <= watch_th:
        return "WATCH"
    elif depth_cm <= high_th:
        return "HIGH"
    else:
        return "SEVERE"


def get_risk_summary(
    depth_cm_grid: np.ndarray,
    safe_threshold_cm: float = None,
    watch_threshold_cm: float = None,
    high_threshold_cm: float = None,
) -> Dict[str, int]:
    """
    Computes count of cells falling into each risk category for a 2D water depth grid.

    Args:
        depth_cm_grid: 2D NumPy array of water depth in centimetres.

    Returns:
        Dictionary mapping risk tier names to integer cell counts.
    """
    safe_th = safe_threshold_cm if safe_threshold_cm is not None else settings.risk_threshold_safe_cm
    watch_th = watch_threshold_cm if watch_threshold_cm is not None else settings.risk_threshold_watch_cm
    high_th = high_threshold_cm if high_threshold_cm is not None else settings.risk_threshold_high_cm

    total_cells = depth_cm_grid.size
    if total_cells == 0:
        return {"SAFE": 0, "WATCH": 0, "HIGH": 0, "SEVERE": 0}

    safe_count = int(np.sum(depth_cm_grid <= safe_th))
    watch_count = int(np.sum((depth_cm_grid > safe_th) & (depth_cm_grid <= watch_th)))
    high_count = int(np.sum((depth_cm_grid > watch_th) & (depth_cm_grid <= high_th)))
    severe_count = int(np.sum(depth_cm_grid > high_th))

    return {
        "SAFE": safe_count,
        "WATCH": watch_count,
        "HIGH": high_count,
        "SEVERE": severe_count,
    }
