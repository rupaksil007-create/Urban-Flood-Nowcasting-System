import os
import pytest
from datetime import datetime
from pydantic import ValidationError
from src.rainfall.models import RainfallRecord
from src.rainfall.loader import load_rainfall_from_csv

def test_valid_rainfall_record_model():
    """Verify that the RainfallRecord model correctly validates valid data."""
    record = RainfallRecord(
        timestamp="2026-08-23T17:00:00Z",
        latitude=22.5726,
        longitude=88.4339,
        rainfall_mm_hr=12.5
    )
    assert record.latitude == 22.5726
    assert record.longitude == 88.4339
    assert record.rainfall_mm_hr == 12.5
    assert isinstance(record.timestamp, datetime)

def test_invalid_latitude_model():
    """Verify that latitude constraints work (-90 to 90)."""
    with pytest.raises(ValidationError) as excinfo:
        RainfallRecord(
            timestamp="2026-08-23T17:00:00Z",
            latitude=95.0,  # Invalid (>90)
            longitude=88.4339,
            rainfall_mm_hr=12.5
        )
    assert "latitude" in str(excinfo.value)

    with pytest.raises(ValidationError):
        RainfallRecord(
            timestamp="2026-08-23T17:00:00Z",
            latitude=-91.0,  # Invalid (<-90)
            longitude=88.4339,
            rainfall_mm_hr=12.5
        )

def test_invalid_longitude_model():
    """Verify that longitude constraints work (-180 to 180)."""
    with pytest.raises(ValidationError) as excinfo:
        RainfallRecord(
            timestamp="2026-08-23T17:00:00Z",
            latitude=22.5726,
            longitude=185.0,  # Invalid (>180)
            rainfall_mm_hr=12.5
        )
    assert "longitude" in str(excinfo.value)

    with pytest.raises(ValidationError):
        RainfallRecord(
            timestamp="2026-08-23T17:00:00Z",
            latitude=22.5726,
            longitude=-181.0,  # Invalid (<-180)
            rainfall_mm_hr=12.5
        )

def test_negative_rainfall_model():
    """Verify that negative rainfall intensity is rejected."""
    with pytest.raises(ValidationError) as excinfo:
        RainfallRecord(
            timestamp="2026-08-23T17:00:00Z",
            latitude=22.5726,
            longitude=88.4339,
            rainfall_mm_hr=-1.5  # Invalid (<0)
        )
    assert "rainfall_mm_hr" in str(excinfo.value)

def test_invalid_timestamp_model():
    """Verify that malformed timestamp strings are rejected."""
    with pytest.raises(ValidationError) as excinfo:
        RainfallRecord(
            timestamp="not-a-datetime-string",  # Invalid format
            latitude=22.5726,
            longitude=88.4339,
            rainfall_mm_hr=12.5
        )
    assert "timestamp" in str(excinfo.value)

def test_loader_valid_csv():
    """Test loading a valid CSV file (the synthetic sample dataset)."""
    sample_path = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "../data/sample/rainfall_sample.csv")
    )
    records = load_rainfall_from_csv(sample_path)
    assert len(records) == 7
    assert records[0].latitude == 22.5726
    assert records[0].longitude == 88.4339
    assert records[0].rainfall_mm_hr == 12.5
    assert isinstance(records[0].timestamp, datetime)

def test_loader_invalid_csv_data(tmp_path):
    """Test loading a CSV file with an invalid row."""
    # Write a test CSV with a negative rainfall value
    invalid_csv = tmp_path / "invalid_rainfall.csv"
    invalid_csv.write_text(
        "timestamp,latitude,longitude,rainfall_mm_hr\n"
        "2026-08-23T17:00:00Z,22.5726,88.4339,-5.0\n"
    )
    with pytest.raises(ValidationError) as excinfo:
        load_rainfall_from_csv(str(invalid_csv))
    # Check that error locates the failure to the first row (index 0)
    assert "row" in str(excinfo.value)
    assert "0" in str(excinfo.value)
