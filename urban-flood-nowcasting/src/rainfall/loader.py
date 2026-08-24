import os
import pandas as pd
from typing import List
from pydantic import ValidationError
from src.rainfall.models import RainfallRecord, RainfallDataset

def load_rainfall_from_csv(file_path: str) -> List[RainfallRecord]:
    """
    Loads rainfall records from a CSV file, validating them against the RainfallRecord schema.
    
    The CSV file must contain the following columns:
      - timestamp (parseable as a datetime)
      - latitude (range: -90.0 to 90.0)
      - longitude (range: -180.0 to 180.0)
      - rainfall_mm_hr (must be >= 0)
      
    Comment lines starting with '#' (e.g., metadata labels) are automatically ignored.
    
    Args:
        file_path (str): Absolute or relative path to the CSV file.
        
    Returns:
        List[RainfallRecord]: List of validated RainfallRecord instances.
        
    Raises:
        FileNotFoundError: If the file_path does not exist.
        ValueError: If required columns are missing.
        ValidationError: If any cell value fails validation criteria.
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"Rainfall CSV file not found at: {file_path}")
        
    # Read the CSV using pandas, ignoring lines starting with '#'
    df = pd.read_csv(file_path, comment='#')
    
    # Validate columns
    required_cols = {"timestamp", "latitude", "longitude", "rainfall_mm_hr"}
    missing_cols = required_cols - set(df.columns)
    if missing_cols:
        raise ValueError(f"Missing required columns in CSV: {missing_cols}")
        
    records: List[RainfallRecord] = []
    
    # Validate each row
    for index, row in df.iterrows():
        try:
            # Handle potential nan values or float representation from pandas
            timestamp_val = row["timestamp"]
            
            # Construct dictionary for validation
            record_data = {
                "timestamp": timestamp_val,
                "latitude": float(row["latitude"]),
                "longitude": float(row["longitude"]),
                "rainfall_mm_hr": float(row["rainfall_mm_hr"])
            }
            
            # Pydantic validation
            record = RainfallRecord(**record_data)
            records.append(record)
        except (ValidationError, ValueError, TypeError) as e:
            # Re-raise with specific row details for better debugging
            raise ValidationError.from_exception_data(
                title="RainfallRecordCSVValidationError",
                line_errors=[
                    {
                        "loc": ("row", index),
                        "input": dict(row),
                        "type": "value_error",
                        "ctx": {"error": str(e)},
                    }
                ]
            ) from e
            
    return records
