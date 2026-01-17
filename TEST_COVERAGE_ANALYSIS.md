# Test Coverage Analysis for NC-Boulders

## Current State

**Test Coverage: 0%**

The codebase currently has **no automated tests**. There are no test files, no testing framework configured, and no CI/CD pipeline for running tests.

### Codebase Statistics
- **Python files**: 16 scripts (~5,000 lines)
- **R scripts**: 13 analysis scripts
- **Shell scripts**: 5 orchestration scripts

---

## Recommended Testing Strategy

### Priority 1: Core Geospatial Functions (High Impact)

These pure functions are the heart of the analysis pipeline and are highly testable without external dependencies.

#### File: `05_analyze_results/analyze_detections.py`

| Function | Lines | Priority | Test Approach |
|----------|-------|----------|---------------|
| `get_utm_crs()` | 58-82 | **High** | Unit test with known coordinates → expected EPSG codes |
| `resample_linestring()` | 85-105 | **High** | Test with synthetic LineStrings of known lengths |
| `compute_curvature()` | 108-163 | **High** | Test with straight line (curvature=0) and known circular arcs |
| `compute_station_and_distance()` | 166-197 | **High** | Test with points at known positions relative to a centerline |
| `interpolate_curvature()` | 200-221 | **Medium** | Test interpolation at known station values |
| `match_before_after()` | 224-281 | **High** | Test with synthetic point clouds with known matches |
| `perform_clustering()` | 284-305 | **High** | Test DBSCAN with known cluster patterns |

**Recommended Tests:**
```python
# Example test cases needed:

def test_get_utm_crs_north_carolina():
    """NC coordinates should return UTM Zone 17N (EPSG:32617)"""
    # Test with Linville River coordinates (~-81.9, 35.9)

def test_resample_linestring_preserves_length():
    """Resampled points should span the same total distance"""

def test_compute_curvature_straight_line():
    """A straight line should have curvature ~0 everywhere"""

def test_compute_curvature_circular_arc():
    """A circular arc of radius R should have curvature ~1/R"""

def test_match_before_after_identical_points():
    """Identical points should match with displacement ~0"""

def test_match_before_after_threshold():
    """Points beyond threshold should be marked as 'disappeared'"""

def test_perform_clustering_known_clusters():
    """Points in tight groups should form clusters"""
```

#### File: `05_analyze_results/improved_boulder_matching.py`

| Function | Lines | Priority | Test Approach |
|----------|-------|----------|---------------|
| `compute_normalized_area_difference()` | 105-122 | **High** | Test with known area pairs |
| `compute_match_score()` | 125-154 | **High** | Test score calculation with known inputs |
| `match_boulders_enhanced()` | 157-323 | **High** | Test with synthetic before/after datasets |

**Recommended Tests:**
```python
def test_normalized_area_difference_identical():
    """Identical areas should return 0"""

def test_normalized_area_difference_double():
    """Area ratio of 2:1 should return specific value"""

def test_match_score_weights():
    """Verify distance and area weights are applied correctly"""

def test_match_boulders_area_ratio_constraint():
    """Boulders exceeding max_area_ratio should not match"""
```

---

### Priority 2: Data Processing & Merging Functions (Medium Impact)

#### File: `04_merge_results/merge_all_river_results.py`

| Function | Lines | Priority | Test Approach |
|----------|-------|----------|---------------|
| `parse_name()` | 17-41 | **High** | Test filename parsing with various naming patterns |
| `merge_river()` | 44-101 | **Medium** | Integration test with temp GeoJSON files |

**Recommended Tests:**
```python
def test_parse_name_standard_format():
    """'Cane_before_008_042_boulders.geojson' should parse correctly"""

def test_parse_name_missing_parts():
    """Malformed filenames should return None for missing parts"""

def test_merge_river_preserves_all_features():
    """All features from input files should appear in merged output"""

def test_merge_river_adds_metadata():
    """Each feature should have river, time, tile_x, tile_y properties"""
```

#### File: `01_download_imagery/download_river_imagery.py`

| Function | Lines | Priority | Test Approach |
|----------|-------|----------|---------------|
| `get_tile_bboxes()` | 48-62 | **High** | Test tile generation for known bounding boxes |
| `tile_intersects_polygon()` | 65-69 | **High** | Test with known intersecting/non-intersecting geometries |

**Recommended Tests:**
```python
def test_get_tile_bboxes_count():
    """Known bbox should generate expected number of tiles"""

def test_get_tile_bboxes_coverage():
    """Generated tiles should cover the entire input bbox"""

def test_tile_intersects_polygon_inside():
    """Tiles completely inside polygon should intersect"""

def test_tile_intersects_polygon_outside():
    """Tiles completely outside polygon should not intersect"""

def test_tile_intersects_polygon_partial():
    """Tiles partially overlapping should intersect"""
```

---

### Priority 3: Pipeline Orchestration (Medium Impact)

#### File: `process_detections.py`

| Class/Function | Lines | Priority | Test Approach |
|----------------|-------|----------|---------------|
| `RiverStatus.__init__()` | 40-42 | **Low** | Basic construction |
| `RiverStatus.check_*()` | 44-98 | **Medium** | Test with mock filesystem |
| `create_single_river_merge_script()` | 366-447 | **Low** | Verify script content generation |

**Recommended Tests:**
```python
def test_river_status_check_merged_geojson_exists(tmp_path):
    """Should return True when merged file exists"""

def test_river_status_check_merged_geojson_missing(tmp_path):
    """Should return False when merged file is missing"""

def test_get_centerline_path_primary(tmp_path):
    """Should find River.kml if it exists"""

def test_get_centerline_path_alternate(tmp_path):
    """Should find River_centerline.kml as fallback"""
```

---

### Priority 4: Edge Cases & Error Handling

These tests ensure robustness when encountering unusual data:

```python
# Empty data handling
def test_match_before_after_empty_before():
    """Should handle empty 'before' dataset gracefully"""

def test_match_before_after_empty_after():
    """Should handle empty 'after' dataset gracefully"""

def test_perform_clustering_few_points():
    """Should return all noise labels when points < min_samples"""

# Invalid input handling
def test_compute_curvature_two_points():
    """Should return zeros for lines with < 3 points"""

def test_get_utm_crs_southern_hemisphere():
    """Should correctly handle southern hemisphere coordinates"""

# Boundary conditions
def test_resample_linestring_interval_larger_than_line():
    """Should handle interval > line length"""

def test_interpolate_curvature_outside_range():
    """Should return fill_value (0) for stations outside centerline"""
```

---

### Priority 5: Integration Tests

Test complete workflow pipelines:

```python
def test_full_preprocessing_pipeline(tmp_path, sample_geojson, sample_centerline):
    """Test complete analyze_detections.py workflow"""
    # 1. Load sample data
    # 2. Run process_detections()
    # 3. Verify output CSV structure and content

def test_boulder_matching_pipeline(tmp_path, sample_detections):
    """Test complete improved_boulder_matching.py workflow"""
    # 1. Create test GeoJSON with known before/after boulders
    # 2. Run matching
    # 3. Verify expected matches
```

---

## Proposed Test Structure

```
nc-boulders/
├── tests/
│   ├── __init__.py
│   ├── conftest.py                    # Shared fixtures
│   ├── fixtures/                       # Test data files
│   │   ├── sample_detections.geojson
│   │   ├── sample_centerline.kml
│   │   └── sample_tiles/
│   ├── unit/
│   │   ├── test_geospatial.py         # UTM, curvature, distance calculations
│   │   ├── test_matching.py           # Boulder matching algorithms
│   │   ├── test_clustering.py         # DBSCAN clustering
│   │   ├── test_merging.py            # GeoJSON merging
│   │   └── test_tile_generation.py    # Tile bbox calculations
│   └── integration/
│       ├── test_preprocessing_pipeline.py
│       └── test_matching_pipeline.py
├── pytest.ini
└── requirements-dev.txt
```

---

## Recommended `pytest.ini`

```ini
[pytest]
testpaths = tests
python_files = test_*.py
python_functions = test_*
addopts = -v --tb=short
markers =
    slow: marks tests as slow (deselect with '-m "not slow"')
    integration: marks tests as integration tests
    requires_gdal: tests requiring GDAL installation
```

---

## Recommended `requirements-dev.txt`

```
pytest>=7.0
pytest-cov>=4.0
pytest-mock>=3.0
hypothesis>=6.0          # Property-based testing for geospatial functions
geopandas>=1.0           # Already in environment.yml
shapely>=2.0             # Already in environment.yml
numpy>=2.0               # Already in environment.yml
```

---

## Test Coverage Goals

| Phase | Coverage Target | Focus Areas |
|-------|-----------------|-------------|
| Phase 1 | 40% | Core geospatial functions, matching algorithms |
| Phase 2 | 60% | Data processing, merging, pipeline orchestration |
| Phase 3 | 75% | Edge cases, error handling, integration tests |

---

## Specific Vulnerability Areas (High Priority for Testing)

### 1. **Curvature Calculation** (`compute_curvature`)
- The Menger curvature formula can produce division by zero when points are collinear
- Window edge effects may cause unexpected values at line endpoints
- **Risk**: Incorrect curvature values affect statistical analysis

### 2. **Boulder Matching** (`match_before_after`, `match_boulders_enhanced`)
- Greedy matching may miss optimal global assignments
- One-to-many and many-to-one scenarios need careful handling
- **Risk**: Incorrect movement statistics, false positives/negatives

### 3. **UTM Zone Detection** (`get_utm_crs`)
- Edge cases at UTM zone boundaries (every 6° longitude)
- Areas spanning multiple zones
- **Risk**: Large coordinate errors if wrong zone selected

### 4. **DBSCAN Clustering** (`perform_clustering`)
- Sensitive to eps and min_samples parameters
- May not handle elongated clusters well
- **Risk**: Misidentified deposition zones

### 5. **File Path Handling** (multiple files)
- Mixed path separators (Windows vs Unix)
- Special characters in river names
- **Risk**: Pipeline failures on certain systems

---

## Sample Test Implementation

Here's a starter test file demonstrating the recommended approach:

```python
# tests/unit/test_geospatial.py

import pytest
import numpy as np
from shapely.geometry import Point, LineString
import sys
sys.path.insert(0, '05_analyze_results')
from analyze_detections import (
    get_utm_crs,
    resample_linestring,
    compute_curvature,
    compute_station_and_distance
)
import geopandas as gpd


class TestGetUtmCrs:
    """Tests for UTM CRS detection."""

    def test_north_carolina_coordinates(self):
        """NC coordinates should return UTM Zone 17N."""
        # Create a point in North Carolina (Linville River area)
        gdf = gpd.GeoDataFrame(
            geometry=[Point(-81.9, 35.9)],
            crs="EPSG:4326"
        )
        result = get_utm_crs(gdf.geometry)
        assert result == "EPSG:32617"

    def test_california_coordinates(self):
        """California coordinates should return UTM Zone 10N or 11N."""
        gdf = gpd.GeoDataFrame(
            geometry=[Point(-122.4, 37.8)],  # San Francisco
            crs="EPSG:4326"
        )
        result = get_utm_crs(gdf.geometry)
        assert result == "EPSG:32610"

    def test_southern_hemisphere(self):
        """Southern hemisphere should return 327xx EPSG codes."""
        gdf = gpd.GeoDataFrame(
            geometry=[Point(-43.2, -22.9)],  # Rio de Janeiro
            crs="EPSG:4326"
        )
        result = get_utm_crs(gdf.geometry)
        assert result == "EPSG:32723"


class TestResampleLinestring:
    """Tests for LineString resampling."""

    def test_correct_number_of_points(self):
        """Should generate expected number of resampled points."""
        line = LineString([(0, 0), (100, 0)])  # 100m line
        points = resample_linestring(line, 10)  # 10m interval
        assert len(points) == 11  # 0, 10, 20, ..., 100

    def test_preserves_endpoints(self):
        """First and last points should match line endpoints."""
        line = LineString([(5, 10), (105, 10)])
        points = resample_linestring(line, 20)
        assert points[0].x == pytest.approx(5)
        assert points[0].y == pytest.approx(10)
        # Last point should be at or near the end
        assert points[-1].distance(Point(105, 10)) < 20


class TestComputeCurvature:
    """Tests for curvature calculation."""

    def test_straight_line_zero_curvature(self):
        """A straight line should have zero curvature."""
        points = [Point(i, 0) for i in range(20)]
        curvatures = compute_curvature(points, window=5)
        assert np.allclose(curvatures, 0, atol=1e-10)

    def test_circular_arc_constant_curvature(self):
        """A circular arc should have constant curvature = 1/radius."""
        radius = 50
        angles = np.linspace(0, np.pi/2, 20)
        points = [Point(radius * np.cos(a), radius * np.sin(a)) for a in angles]
        curvatures = compute_curvature(points, window=5)
        # Interior points should have curvature ~1/50 = 0.02
        interior = curvatures[3:-3]
        assert np.mean(interior) == pytest.approx(1/radius, rel=0.2)

    def test_handles_few_points(self):
        """Should return zeros for < 3 points."""
        points = [Point(0, 0), Point(1, 1)]
        curvatures = compute_curvature(points)
        assert len(curvatures) == 2
        assert all(c == 0 for c in curvatures)
```

---

## Next Steps

1. **Set up testing infrastructure**
   - Add `pytest.ini` and `requirements-dev.txt`
   - Create `tests/` directory structure
   - Add `conftest.py` with shared fixtures

2. **Implement Priority 1 tests**
   - Core geospatial functions
   - Matching algorithms
   - Target: 40% coverage

3. **Add CI/CD pipeline**
   - GitHub Actions workflow for running tests on push
   - Coverage reporting

4. **Implement Priority 2-3 tests**
   - Data processing functions
   - Pipeline orchestration
   - Target: 60% coverage

5. **Add property-based tests with Hypothesis**
   - Fuzzing for edge cases
   - Random input validation
