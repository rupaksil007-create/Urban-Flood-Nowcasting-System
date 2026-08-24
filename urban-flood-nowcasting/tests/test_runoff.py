import pytest
from pydantic import ValidationError
from src.hydrology.runoff import calculate_scs_runoff

def test_zero_rainfall():
    """Verify that zero rainfall yields zero runoff and fraction."""
    output = calculate_scs_runoff(rainfall_mm=0.0, curve_number=90.0)
    assert output.runoff_mm == 0.0
    assert output.runoff_fraction == 0.0

def test_rainfall_below_initial_abstraction():
    """
    Verify that rainfall below the initial abstraction (Ia = 0.2 * S) yields zero runoff.
    For CN = 80:
      S = 63.5 mm, Ia = 12.7 mm
      P = 10.0 mm (< 12.7) should produce 0 runoff.
    """
    output = calculate_scs_runoff(rainfall_mm=10.0, curve_number=80.0)
    assert output.retention_mm == 63.5
    assert output.runoff_mm == 0.0
    assert output.runoff_fraction == 0.0

def test_rainfall_producing_runoff():
    """
    Verify runoff calculation with a manually verifiable case.
    For CN = 80:
      S = (25400 / 80) - 254 = 63.5 mm
      Ia = 0.2 * 63.5 = 12.7 mm
      Let P = 50.0 mm (> 12.7)
      Q = (50.0 - 12.7)^2 / (50.0 + 0.8 * 63.5)
        = (37.3)^2 / (50.0 + 50.8)
        = 1391.29 / 100.8
        = 13.802480158730158 mm
      Fraction = 13.80248 / 50.0 = 0.2760496
    """
    output = calculate_scs_runoff(rainfall_mm=50.0, curve_number=80.0)
    assert output.retention_mm == 63.5
    assert pytest.approx(output.runoff_mm, rel=1e-5) == 13.80248
    assert pytest.approx(output.runoff_fraction, rel=1e-5) == 0.27605

def test_completely_impervious_boundary():
    """
    Verify boundary condition of CN = 100 (completely impervious).
    For CN = 100:
      S = 0.0 mm, Ia = 0.0 mm
      If P = 25.0 mm, Q should equal 25.0 mm and fraction should equal 1.0.
    """
    output = calculate_scs_runoff(rainfall_mm=25.0, curve_number=100.0)
    assert output.retention_mm == 0.0
    assert output.runoff_mm == 25.0
    assert output.runoff_fraction == 1.0

def test_invalid_curve_numbers():
    """Verify that curve numbers <= 0 or > 100 raise ValidationErrors."""
    # CN = 0 is invalid (gt=0)
    with pytest.raises(ValidationError):
        calculate_scs_runoff(rainfall_mm=10.0, curve_number=0.0)
        
    # CN = -15 is invalid
    with pytest.raises(ValidationError):
        calculate_scs_runoff(rainfall_mm=10.0, curve_number=-15.0)
        
    # CN = 105 is invalid (le=100)
    with pytest.raises(ValidationError):
        calculate_scs_runoff(rainfall_mm=10.0, curve_number=105.0)

def test_negative_rainfall():
    """Verify that negative rainfall values raise ValidationErrors."""
    with pytest.raises(ValidationError):
        calculate_scs_runoff(rainfall_mm=-5.0, curve_number=90.0)

def test_realistic_synthetic_simulation():
    """
    Simulate a typical heavy monsoon shower over Salt Lake Sector V.
    Assume highly urbanized concrete catchment (CN = 92) and 60mm of rainfall.
    S = 22.087 mm, Ia = 4.417 mm. Runoff should be high.
    """
    output = calculate_scs_runoff(rainfall_mm=60.0, curve_number=92.0)
    assert output.retention_mm == pytest.approx(22.087, abs=1e-3)
    # Ia = 4.4174 mm. P = 60 > Ia
    # Q = (60 - 4.4174)^2 / (60 + 0.8 * 22.087)
    #   = 3089.43 / 77.67 = 39.776 mm
    assert output.runoff_mm > 35.0
    assert output.runoff_fraction > 0.65
