import pytest
from src.config.settings import settings


@pytest.fixture(autouse=True)
def set_default_test_gis_provider(monkeypatch):
    """
    Ensure unit tests default to 'synthetic' GIS provider unless explicitly overridden,
    maintaining test isolation from local real GIS dataset configurations.
    """
    monkeypatch.setattr(settings, "gis_provider_type", "synthetic")
