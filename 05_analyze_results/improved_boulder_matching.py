#!/usr/bin/env python3
"""
Enhanced boulder matching algorithm incorporating area similarity.

Improvements over basic KDTree matching:
1. Considers boulder area in addition to spatial proximity
2. Uses weighted scoring: distance + area difference
3. Optional downstream-only constraint
4. Better handling of one-to-many scenarios
5. Quality metrics for match confidence

Usage:
    python improved_boulder_matching.py \
        --detections boulder_detections.geojson \
        --output matched_boulders.csv \
        --max_distance 10 \
        --max_area_ratio 2.0 \
        --downstream_only
"""

import argparse
import warnings
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import KDTree
from shapely.geometry import Point


# ==============================================================================
# UTILITY FUNCTIONS
# ==============================================================================

def get_utm_crs(gdf):
    """
    Automatically determine appropriate UTM CRS from GeoDataFrame centroid.

    Args:
        gdf: GeoDataFrame

    Returns:
        pyproj.CRS: UTM CRS object
    """
    # Get centroid of all geometries
    centroid = gdf.geometry.union_all().centroid
    lon, lat = centroid.x, centroid.y

    # Calculate UTM zone
    utm_zone = int((lon + 180) / 6) + 1

    # Determine hemisphere
    hemisphere = 'north' if lat >= 0 else 'south'

    # Create EPSG code
    if hemisphere == 'north':
        epsg = 32600 + utm_zone
    else:
        epsg = 32700 + utm_zone

    return f"EPSG:{epsg}"

warnings.filterwarnings('ignore', category=FutureWarning)


# ==============================================================================
# CONFIGURATION PARAMETERS
# ==============================================================================

# Maximum matching distance (meters)
MAX_DISTANCE_M = 10.0

# Maximum area ratio for matching (larger/smaller must be < this value)
MAX_AREA_RATIO = 2.0

# Weights for combined score (must sum to 1.0)
DISTANCE_WEIGHT = 0.6
AREA_WEIGHT = 0.4

# Movement direction constraint
DOWNSTREAM_ONLY = False  # Set to True to enforce downstream-only movement

# Minimum boulder area to consider (m²) - filters noise
MIN_BOULDER_AREA = 0.5


# ==============================================================================
# ENHANCED MATCHING FUNCTIONS
# ==============================================================================

def compute_boulder_areas(gdf):
    """
    Compute area for each boulder polygon.
    
    Args:
        gdf: GeoDataFrame with boulder polygons
        
    Returns:
        Array of areas in square meters
    """
    return gdf.geometry.area.values


def compute_normalized_area_difference(area1, area2):
    """
    Compute normalized area difference (0-1 scale).
    
    Uses symmetric relative difference:
    diff = |area1 - area2| / mean(area1, area2)
    
    Args:
        area1: First area
        area2: Second area
        
    Returns:
        Normalized difference (0 = identical, 1 = 100% different)
    """
    mean_area = (area1 + area2) / 2
    if mean_area == 0:
        return 1.0
    return abs(area1 - area2) / mean_area


def compute_match_score(distance, area1, area2, 
                        distance_weight=0.6, area_weight=0.4,
                        max_distance=10.0):
    """
    Compute combined match score from distance and area similarity.
    
    Lower score = better match
    
    Args:
        distance: Spatial distance (m)
        area1: Area of first boulder (m²)
        area2: Area of second boulder (m²)
        distance_weight: Weight for distance component (0-1)
        area_weight: Weight for area component (0-1)
        max_distance: Maximum distance for normalization
        
    Returns:
        Combined match score (0 = perfect, higher = worse)
    """
    # Normalize distance to 0-1 scale
    norm_distance = min(distance / max_distance, 1.0)
    
    # Compute normalized area difference
    norm_area_diff = compute_normalized_area_difference(area1, area2)
    
    # Combined score
    score = (distance_weight * norm_distance + 
             area_weight * norm_area_diff)
    
    return score


def match_boulders_enhanced(before_gdf, after_gdf, 
                            max_distance_m=10.0,
                            max_area_ratio=2.0,
                            distance_weight=0.6,
                            area_weight=0.4,
                            downstream_only=False,
                            centerline=None):
    """
    Match before and after boulders using enhanced algorithm.
    
    Args:
        before_gdf: GeoDataFrame of before detections
        after_gdf: GeoDataFrame of after detections
        max_distance_m: Maximum spatial distance for matching (m)
        max_area_ratio: Maximum ratio of larger/smaller area
        distance_weight: Weight for distance in combined score
        area_weight: Weight for area in combined score
        downstream_only: If True, only allow downstream movement
        centerline: LineString for downstream direction (required if downstream_only)
        
    Returns:
        DataFrame with columns: before_idx, after_idx, distance_m, 
                               before_area, after_area, area_ratio, 
                               match_score, status
    """
    if len(before_gdf) == 0 or len(after_gdf) == 0:
        print("  Warning: No before or after detections to match")
        return pd.DataFrame(columns=[
            'before_idx', 'after_idx', 'distance_m', 
            'before_area', 'after_area', 'area_ratio',
            'match_score', 'status'
        ])
    
    # Compute areas
    before_areas = compute_boulder_areas(before_gdf)
    after_areas = compute_boulder_areas(after_gdf)
    
    # Get centroids
    before_coords = np.array([
        [geom.centroid.x, geom.centroid.y] 
        for geom in before_gdf.geometry
    ])
    after_coords = np.array([
        [geom.centroid.x, geom.centroid.y] 
        for geom in after_gdf.geometry
    ])
    
    # If downstream_only, compute station values
    before_stations = None
    after_stations = None
    if downstream_only:
        if centerline is None:
            raise ValueError("centerline required for downstream_only mode")
        before_stations = np.array([
            centerline.project(Point(coord)) 
            for coord in before_coords
        ])
        after_stations = np.array([
            centerline.project(Point(coord)) 
            for coord in after_coords
        ])
    
    # Build KDTree for initial spatial filtering
    tree = KDTree(after_coords)
    
    # Query k nearest neighbors (use k=3 to handle ambiguous cases)
    k = min(3, len(after_coords))
    distances, indices = tree.query(before_coords, k=k)
    
    # If k=1, reshape to 2D
    if k == 1:
        distances = distances.reshape(-1, 1)
        indices = indices.reshape(-1, 1)
    
    matches = []
    matched_after = set()
    
    for before_idx, (neighbor_dists, neighbor_idxs) in enumerate(
        zip(distances, indices)
    ):
        best_match = None
        best_score = float('inf')
        
        # Evaluate each neighbor
        for dist, after_idx in zip(neighbor_dists, neighbor_idxs):
            # Skip if too far
            if dist > max_distance_m:
                continue
            
            # Skip if already matched (greedy assignment)
            if after_idx in matched_after:
                continue
            
            # Check area ratio
            area_ratio = max(
                before_areas[before_idx] / after_areas[after_idx],
                after_areas[after_idx] / before_areas[before_idx]
            )
            if area_ratio > max_area_ratio:
                continue
            
            # Check downstream constraint
            if downstream_only:
                # After should be >= before (downstream direction)
                if after_stations[after_idx] < before_stations[before_idx]:
                    continue
            
            # Compute match score
            score = compute_match_score(
                dist,
                before_areas[before_idx],
                after_areas[after_idx],
                distance_weight=distance_weight,
                area_weight=area_weight,
                max_distance=max_distance_m
            )
            
            # Update best match
            if score < best_score:
                best_score = score
                best_match = {
                    'before_idx': before_idx,
                    'after_idx': int(after_idx),
                    'distance_m': float(dist),
                    'before_area': float(before_areas[before_idx]),
                    'after_area': float(after_areas[after_idx]),
                    'area_ratio': float(area_ratio),
                    'match_score': float(score)
                }
        
        # Record best match or disappearance
        if best_match is not None:
            # Determine status based on distance
            if best_match['distance_m'] < 0.5:
                best_match['status'] = 'matched'  # Stationary
            else:
                best_match['status'] = 'moved'
            
            matches.append(best_match)
            matched_after.add(best_match['after_idx'])
        else:
            matches.append({
                'before_idx': before_idx,
                'after_idx': -1,
                'distance_m': np.nan,
                'before_area': float(before_areas[before_idx]),
                'after_area': np.nan,
                'area_ratio': np.nan,
                'match_score': np.nan,
                'status': 'disappeared'
            })
    
    # Add unmatched "after" boulders as new appearances
    for after_idx in range(len(after_gdf)):
        if after_idx not in matched_after:
            matches.append({
                'before_idx': -1,
                'after_idx': after_idx,
                'distance_m': np.nan,
                'before_area': np.nan,
                'after_area': float(after_areas[after_idx]),
                'area_ratio': np.nan,
                'match_score': np.nan,
                'status': 'appeared'
            })
    
    return pd.DataFrame(matches)


# ==============================================================================
# MAIN PROCESSING
# ==============================================================================

def process_boulder_matching(detections_path, output_path,
                             max_distance=10.0,
                             max_area_ratio=2.0,
                             min_boulder_area=0.5,
                             downstream_only=False,
                             centerline_path=None):
    """
    Main processing function for enhanced boulder matching.
    """
    print("="*70)
    print("ENHANCED BOULDER MATCHING")
    print("="*70)
    
    # Load detections
    print(f"\n[1] Loading detections from {detections_path}...")
    detections = gpd.read_file(detections_path)
    print(f"  Loaded {len(detections)} total detections")

    # Filter by area
    if 'time' not in detections.columns:
        raise ValueError("Detections must have 'time' column (before/after)")

    # Reproject to UTM if needed for accurate area calculation
    if detections.crs.is_geographic:
        print("  Detections in geographic CRS, reprojecting to UTM for area calculation...")
        utm_crs = get_utm_crs(detections)
        detections = detections.to_crs(utm_crs)
        print(f"    Reprojected to {utm_crs}")

    # Compute areas
    detections['area_m2'] = detections.geometry.area
    
    # Filter minimum area
    n_before = len(detections)
    detections = detections[detections.area_m2 >= min_boulder_area].copy()
    n_filtered = n_before - len(detections)
    if n_filtered > 0:
        print(f"  Filtered {n_filtered} detections below {min_boulder_area} m²")
    
    # Split by time
    before_gdf = detections[detections.time == 'before'].copy()
    after_gdf = detections[detections.time == 'after'].copy()
    
    print(f"\n  Before: {len(before_gdf)} boulders")
    print(f"    Area range: {before_gdf.area_m2.min():.2f} - {before_gdf.area_m2.max():.2f} m²")
    print(f"    Mean area: {before_gdf.area_m2.mean():.2f} m²")
    
    print(f"\n  After: {len(after_gdf)} boulders")
    print(f"    Area range: {after_gdf.area_m2.min():.2f} - {after_gdf.area_m2.max():.2f} m²")
    print(f"    Mean area: {after_gdf.area_m2.mean():.2f} m²")
    
    # Load centerline if needed
    centerline = None
    if downstream_only:
        if centerline_path is None:
            raise ValueError("centerline_path required for downstream_only mode")
        print(f"\n[2] Loading centerline from {centerline_path}...")
        centerline_gdf = gpd.read_file(centerline_path)
        
        # Get first LineString geometry
        for geom in centerline_gdf.geometry:
            if geom.geom_type == 'LineString':
                centerline = geom
                break
            elif geom.geom_type == 'MultiLineString':
                centerline = list(geom.geoms)[0]
                break
        
        if centerline is None:
            raise ValueError("No LineString found in centerline file")
        
        # Reproject if needed
        if centerline_gdf.crs != detections.crs:
            centerline_gdf = centerline_gdf.to_crs(detections.crs)
            centerline = centerline_gdf.geometry.iloc[0]
        
        print(f"  Centerline length: {centerline.length:.1f} m")
    
    # Perform matching
    print(f"\n[{3 if downstream_only else 2}] Matching boulders...")
    print(f"  Parameters:")
    print(f"    Max distance: {max_distance} m")
    print(f"    Max area ratio: {max_area_ratio}")
    print(f"    Distance weight: {DISTANCE_WEIGHT}")
    print(f"    Area weight: {AREA_WEIGHT}")
    print(f"    Downstream only: {downstream_only}")
    
    matches_df = match_boulders_enhanced(
        before_gdf,
        after_gdf,
        max_distance_m=max_distance,
        max_area_ratio=max_area_ratio,
        distance_weight=DISTANCE_WEIGHT,
        area_weight=AREA_WEIGHT,
        downstream_only=downstream_only,
        centerline=centerline
    )
    
    # Summary statistics
    print(f"\n[{4 if downstream_only else 3}] Match summary:")
    status_counts = matches_df.status.value_counts()
    for status, count in status_counts.items():
        pct = 100 * count / len(matches_df)
        print(f"  {status:12s}: {count:5d} ({pct:5.1f}%)")
    
    # Movement statistics
    moved = matches_df[matches_df.status == 'moved']
    if len(moved) > 0:
        print(f"\n  Movement statistics (n={len(moved)}):")
        print(f"    Distance: {moved.distance_m.mean():.2f} ± {moved.distance_m.std():.2f} m")
        print(f"    Distance range: {moved.distance_m.min():.2f} - {moved.distance_m.max():.2f} m")
        print(f"    Area ratio: {moved.area_ratio.mean():.2f} ± {moved.area_ratio.std():.2f}")
        print(f"    Match score: {moved.match_score.mean():.3f} ± {moved.match_score.std():.3f}")
    
    # Export
    output_path = Path(output_path)
    matches_df.to_csv(output_path, index=False)
    print(f"\n[{5 if downstream_only else 4}] Exported matches to: {output_path}")
    
    print("\n" + "="*70)
    print("MATCHING COMPLETE")
    print("="*70)


# ==============================================================================
# CLI
# ==============================================================================

def main():
    parser = argparse.ArgumentParser(
        description='Enhanced boulder matching with area similarity',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Example usage:
  python improved_boulder_matching.py \\
      --detections linville_boulders_merged.geojson \\
      --output matched_boulders.csv \\
      --max_distance 10 \\
      --max_area_ratio 2.0 \\
      --downstream_only \\
      --centerline Linville_centerline.kml

Matching algorithm:
  1. Spatial filtering: KDTree nearest neighbors within max_distance
  2. Area filtering: Ratio of larger/smaller area < max_area_ratio
  3. Downstream constraint: Optional, requires centerline
  4. Combined scoring: 60% distance + 40% area similarity (configurable)
  5. Greedy assignment: Best match for each before boulder

Output columns:
  - before_idx: Index in before GeoDataFrame (-1 if appeared)
  - after_idx: Index in after GeoDataFrame (-1 if disappeared)
  - distance_m: Spatial distance between centroids
  - before_area: Area of before boulder (m²)
  - after_area: Area of after boulder (m²)
  - area_ratio: Ratio of larger/smaller area
  - match_score: Combined match quality (lower = better)
  - status: matched/moved/appeared/disappeared
        """
    )
    
    parser.add_argument(
        '--detections',
        type=Path,
        required=True,
        help='Path to merged GeoJSON with before/after detections'
    )
    
    parser.add_argument(
        '--output',
        type=Path,
        required=True,
        help='Output CSV path for matches'
    )
    
    parser.add_argument(
        '--max_distance',
        type=float,
        default=MAX_DISTANCE_M,
        help=f'Maximum matching distance in meters (default: {MAX_DISTANCE_M})'
    )
    
    parser.add_argument(
        '--max_area_ratio',
        type=float,
        default=MAX_AREA_RATIO,
        help=f'Maximum area ratio for matching (default: {MAX_AREA_RATIO})'
    )
    
    parser.add_argument(
        '--min_area',
        type=float,
        default=MIN_BOULDER_AREA,
        help=f'Minimum boulder area in m² (default: {MIN_BOULDER_AREA})'
    )
    
    parser.add_argument(
        '--downstream_only',
        action='store_true',
        help='Enforce downstream-only movement constraint'
    )
    
    parser.add_argument(
        '--centerline',
        type=Path,
        help='Path to centerline KML (required if --downstream_only)'
    )
    
    args = parser.parse_args()
    
    # Validate
    if not args.detections.exists():
        parser.error(f"Detections file not found: {args.detections}")
    
    if args.downstream_only and args.centerline is None:
        parser.error("--centerline required when --downstream_only is set")
    
    if args.centerline is not None and not args.centerline.exists():
        parser.error(f"Centerline file not found: {args.centerline}")
    
    # Process
    process_boulder_matching(
        args.detections,
        args.output,
        max_distance=args.max_distance,
        max_area_ratio=args.max_area_ratio,
        min_boulder_area=args.min_area,
        downstream_only=args.downstream_only,
        centerline_path=args.centerline
    )


if __name__ == '__main__':
    main()
