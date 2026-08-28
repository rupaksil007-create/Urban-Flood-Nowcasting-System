"""
Unit tests for flood risk classification module (src/flood/risk.py).
"""

import pytest
import numpy as np
from src.flood.risk import classify_depth, get_risk_summary, RISK_CLASSES


def test_risk_classes_definition():
    assert "SAFE" in RISK_CLASSES
    assert "WATCH" in RISK_CLASSES
    assert "HIGH" in RISK_CLASSES
    assert "SEVERE" in RISK_CLASSES


def test_classify_depth_standard_thresholds():
    # Defaults: Safe <= 2cm, Watch <= 10cm, High <= 25cm, Severe > 25cm
    assert classify_depth(0.0) == "SAFE"
    assert classify_depth(1.5) == "SAFE"
    assert classify_depth(2.0) == "SAFE"
    assert classify_depth(2.1) == "WATCH"
    assert classify_depth(10.0) == "WATCH"
    assert classify_depth(10.1) == "HIGH"
    assert classify_depth(25.0) == "HIGH"
    assert classify_depth(25.1) == "SEVERE"
    assert classify_depth(50.0) == "SEVERE"


def test_classify_depth_custom_thresholds():
    # Custom thresholds: Safe <= 5cm, Watch <= 15cm, High <= 30cm
    assert classify_depth(4.0, safe_threshold_cm=5.0) == "SAFE"
    assert classify_depth(6.0, safe_threshold_cm=5.0, watch_threshold_cm=15.0) == "WATCH"
    assert classify_depth(20.0, watch_threshold_cm=15.0, high_threshold_cm=30.0) == "HIGH"
    assert classify_depth(35.0, high_threshold_cm=30.0) == "SEVERE"


def test_get_risk_summary_grid():
    # 2x2 grid with known depths: 1cm (SAFE), 5cm (WATCH), 15cm (HIGH), 30cm (SEVERE)
    grid = np.array([[1.0, 5.0], [15.0, 30.0]], dtype=np.float64)
    summary = get_risk_summary(grid)

    assert summary["SAFE"] == 1
    assert summary["WATCH"] == 1
    assert summary["HIGH"] == 1
    assert summary["SEVERE"] == 1
    assert sum(summary.values()) == 4


def test_get_risk_summary_all_safe():
    grid = np.zeros((10, 10), dtype=np.float64)
    summary = get_risk_summary(grid)
    assert summary["SAFE"] == 100
    assert summary["WATCH"] == 0
    assert summary["HIGH"] == 0
    assert summary["SEVERE"] == 0
