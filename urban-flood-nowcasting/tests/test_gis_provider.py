"""
Unit tests for GIS Data Provider architecture (src/gis/provider.py).
"""

import pytest
import numpy as np
from src.gis.provider import (
    SyntheticGISProvider,
    RealGISProvider,
    get_gis_provider,
)
from src.gis.models import (
    StudyArea,
    DEMGrid,
    CurveNumberGrid,
    RoadNetwork,
    DrainageNetwork,
    GISDataset,
)


class TestSyntheticGISProvider:
    """Tests verifying SyntheticGISProvider produces compliant data models."""

    def test_get_study_area(self):
        provider = SyntheticGISProvider()
        study = provider.get_study_area()
        assert isinstance(study, StudyArea)
        assert study.name == "Salt Lake Sector V, Kolkata"
        assert study.min_lat < study.max_lat
        assert study.min_lon < study.max_lon

    def test_get_dem(self):
        provider = SyntheticGISProvider(n_rows=20, n_cols=20)
        dem = provider.get_dem()
        assert isinstance(dem, DEMGrid)
        assert dem.n_rows == 20
        assert dem.n_cols == 20
        assert dem.cell_size_m > 0
        assert dem.elevation_m.shape == (20, 20)
        assert np.all(dem.elevation_m >= 2.0)
        assert np.all(dem.elevation_m <= 8.0)

    def test_get_curve_number_grid(self):
        provider = SyntheticGISProvider(n_rows=20, n_cols=20, base_cn=90.0)
        cn_grid = provider.get_curve_number_grid()
        assert isinstance(cn_grid, CurveNumberGrid)
        assert cn_grid.cn_array.shape == (20, 20)
        assert np.all(cn_grid.cn_array >= 50.0)
        assert np.all(cn_grid.cn_array <= 100.0)

    def test_get_road_network(self):
        provider = SyntheticGISProvider()
        roads = provider.get_road_network()
        assert isinstance(roads, RoadNetwork)
        assert len(roads.segments) > 0

    def test_get_drainage_network(self):
        provider = SyntheticGISProvider()
        drainage = provider.get_drainage_network()
        assert isinstance(drainage, DrainageNetwork)
        assert len(drainage.nodes) > 0
        assert len(drainage.edges) > 0

    def test_get_complete_dataset(self):
        provider = SyntheticGISProvider()
        dataset = provider.get_complete_dataset()
        assert isinstance(dataset, GISDataset)
        assert dataset.dem is not None
        assert dataset.cn_grid is not None
        assert dataset.study_area is not None


class TestGISProviderFactory:
    """Tests for provider factory and switching."""

    def test_factory_synthetic(self):
        provider = get_gis_provider("synthetic")
        assert isinstance(provider, SyntheticGISProvider)

    def test_real_provider_missing_dem_raises_informative_error(self):
        provider = RealGISProvider(data_dir="non_existent_folder", dem_filename="missing.tif")
        with pytest.raises(FileNotFoundError, match="Real DEM file not found"):
            provider.get_dem()
