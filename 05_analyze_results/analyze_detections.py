#!/usr/bin/env python3
"""
Preprocess Picterra boulder detection results for statistical analysis in R.

This script:
1. Loads boulder detections from GeoJSON and river centerline from KML
2. Reprojects to appropriate metric CRS (UTM)
3. Computes longitudinal (station_m) and lateral (dist_to_centerline_m) positions
4. Calculates centerline curvature
5. Matches before/after detections to identify movement
6. Performs DBSCAN clustering to identify deposition zones
7. Exports clean CSV for R analysis

Usage:
    python analyze_detections.py \
        --detections ../results/linville/linville_boulders_merged.geojson \
        --centerline ../river_kmls/Linville_centerline.kml \
        --out_dir ../analysis_outputs/linville

Author: Boulder Detection Analysis Pipeline
"""

import argparse
import warnings
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from scipy.spatial import KDTree
from scipy.interpolate import interp1d
from shapely.geometry import Point, LineString
from shapely.ops import nearest_points, linemerge
from sklearn.cluster import DBSCAN

warnings.filterwarnings('ignore', category=FutureWarning)


# ==============================================================================
# CONFIGURATION PARAMETERS
# ==============================================================================

# Matching threshold for before/after boulder pairs (meters)
MATCH_THRESHOLD_M = 10.0

# DBSCAN clustering parameters
DBSCAN_EPS = 15.0  # meters - max distance between points in cluster
DBSCAN_MIN_SAMPLES = 3  # min points to form a cluster

# Centerline resampling interval for curvature calculation (meters)
CENTERLINE_RESAMPLE_M = 10.0


# ==============================================================================
# UTILITY FUNCTIONS
# ==============================================================================

def get_utm_crs(geometry):
    """
    Determine appropriate UTM CRS based on data centroid.

    Args:
        geometry: GeoDataFrame or GeoSeries with geographic coordinates

    Returns:
        pyproj.CRS object for UTM zone
    """
    centroid = geometry.unary_union.centroid
    lon, lat = centroid.x, centroid.y

    # Calculate UTM zone
    utm_zone = int((lon + 180) / 6) + 1

    # Determine hemisphere
    hemisphere = 'north' if lat >= 0 else 'south'

    # Construct EPSG code
    # North: 32600 + zone, South: 32700 + zone
    epsg_code = (32600 if hemisphere == 'north' else 32700) + utm_zone

    print(f"  Auto-detected UTM Zone {utm_zone}{hemisphere[0].upper()} (EPSG:{epsg_code})")
    return f"EPSG:{epsg_code}"


def resample_linestring(line, interval_m):
    """
    Resample a LineString at regular intervals.

    Args:
        line: shapely LineString
        interval_m: resampling interval in meters

    Returns:
        List of Points along the line at regular intervals
    """
    total_length = line.length
    num_points = int(total_length / interval_m) + 1

    points = []
    for i in range(num_points):
        distance = min(i * interval_m, total_length)
        point = line.interpolate(distance)
        points.append(point)

    return points


def compute_curvature(points, window=5):
    """
    Compute curvature at each point along a line.

    Uses a windowed approach to estimate local curvature.

    Args:
        points: List of shapely Points
        window: number of points to use in local fitting

    Returns:
        Array of curvature values (1/meters)
    """
    if len(points) < 3:
        return np.zeros(len(points))

    coords = np.array([[p.x, p.y] for p in points])
    n = len(coords)
    curvatures = np.zeros(n)

    for i in range(n):
        # Define window bounds
        start = max(0, i - window // 2)
        end = min(n, i + window // 2 + 1)

        if end - start < 3:
            curvatures[i] = 0
            continue

        # Get local coordinates
        local_coords = coords[start:end]

        # Fit circle through points using Menger curvature approximation
        # For simplicity, use 3-point curvature if possible
        if len(local_coords) >= 3:
            # Take three evenly spaced points
            idx = np.linspace(0, len(local_coords)-1, 3, dtype=int)
            p1, p2, p3 = local_coords[idx]

            # Menger curvature: k = 4*A / (a*b*c)
            # where A is triangle area, a,b,c are side lengths
            a = np.linalg.norm(p2 - p1)
            b = np.linalg.norm(p3 - p2)
            c = np.linalg.norm(p1 - p3)

            if a * b * c > 0:
                # Area using cross product
                area = 0.5 * abs(np.cross(p2 - p1, p3 - p1))
                curvature = 4 * area / (a * b * c)
                curvatures[i] = curvature
            else:
                curvatures[i] = 0
        else:
            curvatures[i] = 0

    return curvatures


def compute_station_and_distance(points_gdf, centerline):
    """
    Compute station (distance along centerline) and perpendicular distance
    for each point.

    Args:
        points_gdf: GeoDataFrame of points
        centerline: shapely LineString

    Returns:
        DataFrame with station_m and dist_to_centerline_m columns
    """
    stations = []
    distances = []

    for geom in points_gdf.geometry:
        # Find nearest point on centerline
        nearest = nearest_points(geom, centerline)[1]

        # Station is distance along line to nearest point
        station = centerline.project(nearest)

        # Perpendicular distance
        distance = geom.distance(nearest)

        stations.append(station)
        distances.append(distance)

    return pd.DataFrame({
        'station_m': stations,
        'dist_to_centerline_m': distances
    })


def interpolate_curvature(stations, centerline_stations, centerline_curvatures):
    """
    Interpolate curvature values at given stations.

    Args:
        stations: Array of station values to interpolate at
        centerline_stations: Array of station values with known curvature
        centerline_curvatures: Array of curvature values

    Returns:
        Array of interpolated curvature values
    """
    # Create interpolation function
    f = interp1d(
        centerline_stations,
        centerline_curvatures,
        kind='linear',
        bounds_error=False,
        fill_value=0
    )

    return f(stations)


def match_before_after(before_gdf, after_gdf, threshold_m):
    """
    Match before and after detections using KDTree nearest neighbor search.

    Args:
        before_gdf: GeoDataFrame of before detections
        after_gdf: GeoDataFrame of after detections
        threshold_m: maximum matching distance in meters

    Returns:
        DataFrame with columns: before_idx, after_idx, disp_m, status
    """
    if len(before_gdf) == 0 or len(after_gdf) == 0:
        print("  Warning: No before or after detections to match")
        return pd.DataFrame(columns=['before_idx', 'after_idx', 'disp_m', 'status'])

    # Extract coordinates (use centroids for polygons)
    before_coords = np.array([[geom.centroid.x, geom.centroid.y] for geom in before_gdf.geometry])
    after_coords = np.array([[geom.centroid.x, geom.centroid.y] for geom in after_gdf.geometry])

    # Build KDTree for after points
    tree = KDTree(after_coords)

    # Query for each before point
    distances, indices = tree.query(before_coords, k=1)

    # Build matching dataframe
    matches = []
    matched_after = set()

    for before_idx, (after_idx, dist) in enumerate(zip(indices, distances)):
        if dist <= threshold_m:
            matches.append({
                'before_idx': before_idx,
                'after_idx': int(after_idx),
                'disp_m': float(dist),
                'status': 'moved' if dist > 0.5 else 'matched'  # 0.5m tolerance for "no movement"
            })
            matched_after.add(int(after_idx))
        else:
            matches.append({
                'before_idx': before_idx,
                'after_idx': -1,
                'disp_m': np.nan,
                'status': 'disappeared'
            })

    # Add unmatched "after" points as new appearances
    for after_idx in range(len(after_gdf)):
        if after_idx not in matched_after:
            matches.append({
                'before_idx': -1,
                'after_idx': after_idx,
                'disp_m': np.nan,
                'status': 'appeared'
            })

    return pd.DataFrame(matches)


def perform_clustering(geometries, eps, min_samples):
    """
    Perform DBSCAN clustering on geometries.

    Args:
        geometries: GeoSeries of geometries
        eps: DBSCAN eps parameter (max distance between neighbors)
        min_samples: DBSCAN min_samples parameter

    Returns:
        Array of cluster labels (-1 for noise)
    """
    if len(geometries) < min_samples:
        return np.full(len(geometries), -1)

    # Extract coordinates (use centroids for polygons)
    coords = np.array([[geom.centroid.x, geom.centroid.y] for geom in geometries])

    clustering = DBSCAN(eps=eps, min_samples=min_samples)
    labels = clustering.fit_predict(coords)

    return labels


# ==============================================================================
# MAIN PROCESSING PIPELINE
# ==============================================================================

def process_detections(detections_path, centerline_path, out_dir):
    """
    Main processing pipeline for boulder detection analysis.

    Args:
        detections_path: Path to merged GeoJSON file
        centerline_path: Path to river centerline KML
        out_dir: Output directory for CSV files
    """
    print("="*70)
    print("BOULDER DETECTION PREPROCESSING FOR R ANALYSIS")
    print("="*70)

    # Create output directory and subdirectories
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    tables_dir = out_dir / "tables"
    tables_dir.mkdir(exist_ok=True)
    print(f"\nOutput directory: {out_dir}")
    print(f"Tables directory: {tables_dir}")

    # -------------------------------------------------------------------------
    # 1. Load data
    # -------------------------------------------------------------------------
    print("\n[1] Loading data...")
    print(f"  Detections: {detections_path}")
    detections = gpd.read_file(detections_path)
    print(f"  Loaded {len(detections)} boulder detections")

    print(f"  Centerline: {centerline_path}")
    centerline_gdf = gpd.read_file(centerline_path)

    # Collect all LineString segments from all features and merge them
    all_geoms = []
    for geom in centerline_gdf.geometry:
        if geom.geom_type == 'LineString':
            all_geoms.append(geom)
        elif geom.geom_type == 'MultiLineString':
            all_geoms.extend(list(geom.geoms))

    if not all_geoms:
        raise ValueError("No LineString/MultiLineString geometries found in centerline KML")

    if len(all_geoms) > 1:
        print(f"  Found {len(all_geoms)} centerline segments, merging...")
        merged = linemerge(all_geoms)
        if merged.geom_type == 'MultiLineString':
            centerline_geom = max(list(merged.geoms), key=lambda x: x.length)
            print("  Warning: Centerline not fully continuous after merge, using longest section")
        else:
            centerline_geom = merged
            print("  Successfully merged all centerline segments into one LineString")
    else:
        centerline_geom = all_geoms[0]
        print("  Single centerline geometry found, using as is")

    print(f"  Centerline length: {centerline_geom.length:.1f} degrees")

    # -------------------------------------------------------------------------
    # 2. Reproject to metric CRS
    # -------------------------------------------------------------------------
    print("\n[2] Reprojecting to metric CRS...")

    # Determine UTM zone from data
    utm_crs = get_utm_crs(detections.geometry)

    # Reproject
    detections_proj = detections.to_crs(utm_crs)
    centerline_proj = gpd.GeoSeries([centerline_geom], crs=centerline_gdf.crs).to_crs(utm_crs).iloc[0]

    print(f"  Centerline length: {centerline_proj.length:.1f} m")
    print(f"  Detection bounds: {detections_proj.total_bounds}")

    # -------------------------------------------------------------------------
    # 3. Compute centerline stations and curvature
    # -------------------------------------------------------------------------
    print("\n[3] Computing centerline curvature...")

    # Resample centerline
    centerline_points = resample_linestring(centerline_proj, CENTERLINE_RESAMPLE_M)
    print(f"  Resampled to {len(centerline_points)} points at {CENTERLINE_RESAMPLE_M}m intervals")

    # Compute stations for resampled points
    centerline_stations = np.array([centerline_proj.project(Point(p)) for p in centerline_points])

    # Compute curvature
    centerline_curvatures = compute_curvature(centerline_points, window=5)
    print(f"  Curvature range: {centerline_curvatures.min():.6f} to {centerline_curvatures.max():.6f} (1/m)")

    # Export centerline curvature
    centerline_df = pd.DataFrame({
        'station_m': centerline_stations,
        'curvature': centerline_curvatures,
        'x': [p.x for p in centerline_points],
        'y': [p.y for p in centerline_points]
    })
    centerline_out = tables_dir / 'centerline_curvature.csv'
    centerline_df.to_csv(centerline_out, index=False)
    print(f"  Exported centerline curvature to: {centerline_out}")

    # -------------------------------------------------------------------------
    # 4. Compute station and distance for all detections
    # -------------------------------------------------------------------------
    print("\n[4] Computing boulder positions along centerline...")

    position_df = compute_station_and_distance(detections_proj, centerline_proj)
    detections_proj = pd.concat([detections_proj, position_df], axis=1)

    # Interpolate curvature at boulder positions
    detections_proj['curvature'] = interpolate_curvature(
        detections_proj['station_m'].values,
        centerline_stations,
        centerline_curvatures
    )

    print(f"  Station range: {detections_proj.station_m.min():.1f} to {detections_proj.station_m.max():.1f} m")
    print(f"  Distance range: {detections_proj.dist_to_centerline_m.min():.1f} to {detections_proj.dist_to_centerline_m.max():.1f} m")

    # -------------------------------------------------------------------------
    # 5. Match before/after detections
    # -------------------------------------------------------------------------
    print("\n[5] Matching before/after detections...")

    # Split by time period
    before_mask = detections_proj['time'] == 'before'
    after_mask = detections_proj['time'] == 'after'

    before_gdf = detections_proj[before_mask].copy()
    after_gdf = detections_proj[after_mask].copy()

    print(f"  Before: {len(before_gdf)} detections")
    print(f"  After: {len(after_gdf)} detections")
    print(f"  Matching threshold: {MATCH_THRESHOLD_M} m")

    matches_df = match_before_after(before_gdf, after_gdf, MATCH_THRESHOLD_M)

    # Count status categories
    status_counts = matches_df['status'].value_counts()
    print(f"  Matching results:")
    for status, count in status_counts.items():
        print(f"    {status}: {count}")

    # -------------------------------------------------------------------------
    # 6. Assign status and displacement to all detections
    # -------------------------------------------------------------------------
    print("\n[6] Assigning movement status to all detections...")

    # Initialize columns
    detections_proj['status'] = 'unknown'
    detections_proj['disp_m'] = np.nan
    detections_proj['match_id'] = -1

    # Process matches
    match_id_counter = 0

    for _, match in matches_df.iterrows():
        status = match['status']

        if status in ['matched', 'moved']:
            # Both before and after exist
            before_idx = before_gdf.index[match['before_idx']]
            after_idx = after_gdf.index[match['after_idx']]

            detections_proj.loc[before_idx, 'status'] = status
            detections_proj.loc[after_idx, 'status'] = status
            detections_proj.loc[before_idx, 'disp_m'] = match['disp_m']
            detections_proj.loc[after_idx, 'disp_m'] = match['disp_m']
            detections_proj.loc[before_idx, 'match_id'] = match_id_counter
            detections_proj.loc[after_idx, 'match_id'] = match_id_counter
            match_id_counter += 1

        elif status == 'disappeared':
            before_idx = before_gdf.index[match['before_idx']]
            detections_proj.loc[before_idx, 'status'] = 'disappeared'

        elif status == 'appeared':
            after_idx = after_gdf.index[match['after_idx']]
            detections_proj.loc[after_idx, 'status'] = 'appeared'

    print(f"  Created {match_id_counter} matched pairs")

    # -------------------------------------------------------------------------
    # 7. Perform DBSCAN clustering
    # -------------------------------------------------------------------------
    print("\n[7] Performing DBSCAN clustering...")
    print(f"  Parameters: eps={DBSCAN_EPS}m, min_samples={DBSCAN_MIN_SAMPLES}")

    # Cluster separately for before and after
    detections_proj['cluster_id'] = -1

    if len(before_gdf) > 0:
        before_clusters = perform_clustering(before_gdf.geometry, DBSCAN_EPS, DBSCAN_MIN_SAMPLES)
        detections_proj.loc[before_gdf.index, 'cluster_id'] = before_clusters
        n_before_clusters = len(set(before_clusters)) - (1 if -1 in before_clusters else 0)
        print(f"  Before: {n_before_clusters} clusters, {np.sum(before_clusters == -1)} noise points")

    if len(after_gdf) > 0:
        # Offset after cluster IDs to avoid overlap with before
        max_before_cluster = detections_proj['cluster_id'].max()
        after_clusters = perform_clustering(after_gdf.geometry, DBSCAN_EPS, DBSCAN_MIN_SAMPLES)
        # Offset non-noise clusters
        after_clusters_offset = np.where(
            after_clusters >= 0,
            after_clusters + max_before_cluster + 1,
            -1
        )
        detections_proj.loc[after_gdf.index, 'cluster_id'] = after_clusters_offset
        n_after_clusters = len(set(after_clusters)) - (1 if -1 in after_clusters else 0)
        print(f"  After: {n_after_clusters} clusters, {np.sum(after_clusters == -1)} noise points")

    # -------------------------------------------------------------------------
    # 8. Extract coordinates and export final CSV
    # -------------------------------------------------------------------------
    print("\n[8] Preparing final dataset...")

    # Extract x, y coordinates (use centroids for polygons)
    detections_proj['x'] = detections_proj.geometry.centroid.x
    detections_proj['y'] = detections_proj.geometry.centroid.y

    # Calculate area in square meters from polygon geometries
    detections_proj['area_m2'] = detections_proj.geometry.area
    print(f"  Calculated boulder areas (range: {detections_proj['area_m2'].min():.2f} - {detections_proj['area_m2'].max():.2f} m²)")

    # Select and order columns for export
    export_columns = [
        'river', 'time', 'raster_name', 'tile_x', 'tile_y',
        'x', 'y',
        'station_m', 'dist_to_centerline_m', 'curvature',
        'status', 'disp_m', 'match_id', 'cluster_id',
        'area_m2',
        'class_name'
    ]

    # Ensure all columns exist
    for col in export_columns:
        if col not in detections_proj.columns:
            print(f"  Warning: Column '{col}' not found, adding as NA")
            detections_proj[col] = np.nan

    # Create export dataframe
    export_df = detections_proj[export_columns].copy()

    # Sort by river, time, station
    export_df = export_df.sort_values(['river', 'time', 'station_m'])

    # Export to CSV
    detections_out = tables_dir / 'boulder_detections_processed.csv'
    export_df.to_csv(detections_out, index=False)

    print(f"\n  Exported {len(export_df)} detections to: {detections_out}")
    print(f"  Columns: {', '.join(export_columns)}")

    # -------------------------------------------------------------------------
    # 9. Summary statistics
    # -------------------------------------------------------------------------
    print("\n" + "="*70)
    print("SUMMARY STATISTICS")
    print("="*70)

    print(f"\nTotal detections: {len(export_df)}")
    print(f"  Before: {(export_df.time == 'before').sum()}")
    print(f"  After: {(export_df.time == 'after').sum()}")

    print(f"\nMovement status:")
    for status, count in export_df['status'].value_counts().items():
        print(f"  {status}: {count} ({100*count/len(export_df):.1f}%)")

    print(f"\nDisplacement (matched/moved pairs only):")
    moved_pairs = export_df[export_df['status'].isin(['matched', 'moved']) & (export_df['time'] == 'before')]
    if len(moved_pairs) > 0:
        print(f"  Mean: {moved_pairs.disp_m.mean():.2f} m")
        print(f"  Median: {moved_pairs.disp_m.median():.2f} m")
        print(f"  Max: {moved_pairs.disp_m.max():.2f} m")

    print(f"\nClustering:")
    n_clusters = len(set(export_df['cluster_id'])) - (1 if -1 in export_df['cluster_id'].values else 0)
    n_noise = (export_df['cluster_id'] == -1).sum()
    print(f"  Total clusters: {n_clusters}")
    print(f"  Noise points: {n_noise} ({100*n_noise/len(export_df):.1f}%)")

    print("\n" + "="*70)
    print("PREPROCESSING COMPLETE")
    print("="*70)
    print(f"\nOutput files:")
    print(f"  1. {detections_out.name}")
    print(f"  2. {centerline_out.name}")
    print(f"\nReady for statistical analysis in R!")


# ==============================================================================
# COMMAND-LINE INTERFACE
# ==============================================================================

def main():
    parser = argparse.ArgumentParser(
        description='Preprocess boulder detection results for R analysis',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Example usage:
  python analyze_detections.py \\
      --detections ../results/linville/linville_boulders_merged.geojson \\
      --centerline ../river_kmls/Linville_centerline.kml \\
      --out_dir ../analysis_outputs/linville

Output files:
  - boulder_detections_processed.csv: Main analysis dataset
  - centerline_curvature.csv: Centerline curvature profile

Assumptions:
  - Input GeoJSON has properties: river, time, raster_name, tile_x, tile_y, class_name
  - Centerline KML is a single LineString (or will use first/longest)
  - CRS is auto-detected (UTM) based on data centroid
  - Matching threshold: 10m (configurable in script)
  - DBSCAN: eps=15m, min_samples=3 (configurable in script)
        """
    )

    parser.add_argument(
        '--detections',
        type=Path,
        required=True,
        help='Path to merged GeoJSON file with boulder detections'
    )

    parser.add_argument(
        '--centerline',
        type=Path,
        required=True,
        help='Path to river centerline KML file'
    )

    parser.add_argument(
        '--out_dir',
        type=Path,
        required=True,
        help='Output directory for CSV files'
    )

    args = parser.parse_args()

    # Validate inputs
    if not args.detections.exists():
        parser.error(f"Detections file not found: {args.detections}")

    if not args.centerline.exists():
        parser.error(f"Centerline file not found: {args.centerline}")

    # Run processing
    process_detections(args.detections, args.centerline, args.out_dir)


if __name__ == '__main__':
    main()
