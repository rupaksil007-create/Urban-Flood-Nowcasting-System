from src.hydrology.models import RunoffInput, RunoffOutput

def calculate_scs_runoff(rainfall_mm: float, curve_number: float) -> RunoffOutput:
    """
    Computes direct runoff depth from rainfall depth using the SCS Curve Number (SCS-CN) method.
    
    ASSUMPTIONS & DESIGN NOTE:
      The SCS-CN method is a simplified, empirical prototype runoff model. 
      In this initial implementation, a lumped Curve Number is applied. In subsequent 
      development, this will be spatially distributed across Salt Lake Sector V 
      by overlaying GIS land-use/land-cover and soil classification layers.
      
    Equations:
      S = (25400 / CN) - 254
      Ia = 0.2 * S (Initial abstraction representing depression storage, interception, etc.)
      
      If P > Ia:
        Q = (P - Ia)^2 / (P + 0.8 * S)
      Otherwise:
        Q = 0
        
    Where:
      P = rainfall_mm (Total rainfall depth in mm)
      S = retention_mm (Potential maximum retention after runoff begins in mm)
      CN = curve_number (Dimensionless index from 0 to 100)
      Q = runoff_mm (Direct runoff depth in mm)
      Ia = Initial abstraction depth in mm
      
    Args:
        rainfall_mm (float): Rainfall depth in mm (must be >= 0).
        curve_number (float): SCS Curve Number (must be > 0 and <= 100).
        
    Returns:
        RunoffOutput: A validated Pydantic model containing:
          - rainfall_mm: original input depth
          - curve_number: original curve number used
          - retention_mm: S parameter (maximum retention)
          - runoff_mm: Q parameter (runoff depth)
          - runoff_fraction: ratio of Q / P
    """
    # 1. Validate inputs via RunoffInput Pydantic model
    validated = RunoffInput(rainfall_mm=rainfall_mm, curve_number=curve_number)
    P = validated.rainfall_mm
    CN = validated.curve_number
    
    # 2. Compute potential maximum retention S (mm)
    # If CN = 100, S = 0 (completely impervious, all rainfall becomes runoff)
    S = (25400.0 / CN) - 254.0
    
    # 3. Compute initial abstraction (Ia = 0.2 * S)
    Ia = 0.2 * S
    
    # 4. Compute direct runoff Q (mm)
    if P > Ia:
        Q = ((P - Ia) ** 2) / (P + 0.8 * S)
    else:
        Q = 0.0
        
    # 5. Compute runoff fraction (fraction of rainfall converted to runoff)
    runoff_fraction = Q / P if P > 0.0 else 0.0
    
    return RunoffOutput(
        rainfall_mm=P,
        curve_number=CN,
        retention_mm=S,
        runoff_mm=Q,
        # Ensure floating precision errors don't cause it to exceed [0.0, 1.0] bounds
        runoff_fraction=min(max(runoff_fraction, 0.0), 1.0)
    )
