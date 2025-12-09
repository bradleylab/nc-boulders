#!/usr/bin/env python3
"""
Create a manual verification list for boulder movement.

Identifies the most likely/interesting moved boulders and provides
exact image locations for visual verification.

Output: CSV with before/after image locations, coordinates, and metadata
for manual inspection in QGIS or image viewer.

Usage:
    python create_verification_list.py \
        --river Linville \
        --processed_csv ../analysis_outputs/linville/boulder_detections_processed.csv \
        --output verification_list.csv \
        --max_boulders 100
"""

import argparse
import pandas as pd
import numpy as np
import geopandas as gpd
from pathlib import Path
from shapely.geometry import Point


def load_and_process_geojson(geojson_path, crs='EPSG:32617'):
    """
    Load merged GeoJSON and calculate area and pixel coordinates.

    Args:
        geojson_path: Path to merged GeoJSON file
        crs: Target CRS for area calculation

    Returns:
        DataFrame with raster_name, tile_x, tile_y, utm_x, utm_y, pixel_x, pixel_y, area_m2
    """
    print(f"Loading GeoJSON from: {geojson_path}")
    gdf = gpd.read_file(geojson_path)

    # Reproject to UTM if not already
    if gdf.crs != crs:
        gdf = gdf.to_crs(crs)

    # Calculate area in square meters
    gdf['area_m2'] = gdf.geometry.area

    # Calculate centroid
    gdf['centroid'] = gdf.geometry.centroid
    gdf['utm_x'] = gdf.centroid.x
    gdf['utm_y'] = gdf.centroid.y

    # Calculate pixel coordinates within each tile (0-4096)
    # Tile size is 4096x4096 pixels at ~0.15m resolution
    pixel_size = 0.1524  # meters per pixel
    tile_size_pixels = 4096

    # Group by tile to get tile extents
    pixel_coords = []
    for (tile_x, tile_y), group in gdf.groupby(['tile_x', 'tile_y']):
        # Get tile extent in UTM
        min_x, max_x = group.utm_x.min(), group.utm_x.max()
        min_y, max_y = group.utm_y.min(), group.utm_y.max()

        # Tile extent is approximately tile_size_pixels * pixel_size
        # Use the data to infer the tile origin
        tile_origin_x = min_x - (max_x - min_x) * 0.1  # Add small buffer
        tile_origin_y = min_y - (max_y - min_y) * 0.1

        for idx, row in group.iterrows():
            # Calculate pixel position from UTM
            px = int((row.utm_x - tile_origin_x) / pixel_size)
            py = int((row.utm_y - tile_origin_y) / pixel_size)

            # Clamp to valid range
            px = max(0, min(tile_size_pixels - 1, px))
            py = max(0, min(tile_size_pixels - 1, py))

            # Y is flipped in image coordinates (origin at top-left)
            py = tile_size_pixels - py

            pixel_coords.append({
                'idx': idx,
                'pixel_x': px,
                'pixel_y': py
            })

    # Merge pixel coordinates back
    pixel_df = pd.DataFrame(pixel_coords).set_index('idx')
    gdf = gdf.join(pixel_df)

    # Select relevant columns
    result = gdf[['raster_name', 'tile_x', 'tile_y', 'time', 'utm_x', 'utm_y',
                  'pixel_x', 'pixel_y', 'area_m2']].copy()
    result = result.drop(columns=['geometry'], errors='ignore')

    return result


def score_boulder_interest(row):
    """
    Score how interesting/verifiable a boulder movement is.
    
    Criteria:
    - Large boulders (easier to see, more significant)
    - Moderate displacement (3-20m = believable, not too far)
    - Not too close to centerline (avoid water/shadow issues)
    - Good quality match (if available)
    
    Returns:
        float: Interest score (higher = more interesting)
    """
    score = 0.0

    # Size score (if available)
    if 'area_m2' in row and pd.notna(row.get('area_m2')):
        diameter_m = np.sqrt(row['area_m2'] * 4 / np.pi)

        if diameter_m > 2.0:  # Very large boulder
            score += 100
        elif diameter_m > 1.5:  # Large boulder
            score += 75
        elif diameter_m > 1.0:  # Medium-large
            score += 50
        elif diameter_m > 0.5:  # Medium
            score += 25
        else:  # Small
            score += 5
    else:
        # No size data - give moderate score to all
        score += 40
    
    # Displacement score (sweet spot: 3-15m)
    disp_m = row['disp_m'] if pd.notna(row['disp_m']) else 0.0
    
    if 3 <= disp_m <= 8:  # Ideal range
        score += 50
    elif 8 < disp_m <= 15:  # Still good
        score += 35
    elif 2 <= disp_m < 3:  # Marginal but OK
        score += 20
    elif 15 < disp_m <= 25:  # Far but possible
        score += 10
    else:  # Too small or too large
        score += 0
    
    # Distance from centerline (avoid water, prefer channel margins)
    dist_centerline = row['dist_to_centerline_m'] if pd.notna(row['dist_to_centerline_m']) else 0.0
    
    if 5 <= dist_centerline <= 30:  # Channel margins
        score += 30
    elif dist_centerline < 5:  # In channel (might be wet)
        score += 10
    elif 30 < dist_centerline <= 50:  # Further out
        score += 15
    else:  # Too far (might be outside channel)
        score += 0
    
    # Prefer boulders with cluster membership (organized deposits)
    if 'cluster_id' in row and row['cluster_id'] != -1:
        score += 10
    
    return score


def create_verification_list(csv_path, geojson_path, output_path, river_name, max_boulders=100):
    """
    Create verification list from processed boulder detections.

    Args:
        csv_path: Path to boulder_detections_processed.csv
        geojson_path: Path to merged GeoJSON file with polygon geometries
        output_path: Path to output verification CSV
        river_name: River name for filtering
        max_boulders: Maximum number of boulders to include
    """
    print(f"\n{'='*70}")
    print(f"CREATING VERIFICATION LIST FOR {river_name.upper()}")
    print(f"{'='*70}\n")

    # Load GeoJSON data with areas and pixel coordinates
    print(f"Loading and processing GeoJSON...")
    geojson_data = load_and_process_geojson(geojson_path)
    print(f"  Processed {len(geojson_data)} polygons from GeoJSON")

    # Load processed CSV
    print(f"\nLoading processed data from: {csv_path}")
    df = pd.read_csv(csv_path)

    # Match GeoJSON data to CSV by proximity (nearest neighbor within same tile)
    print(f"\nMatching GeoJSON polygons to processed detections by proximity...")
    from scipy.spatial import cKDTree

    matched_data = []
    for (raster, tx, ty, time_period), group in geojson_data.groupby(['raster_name', 'tile_x', 'tile_y', 'time']):
        # Get corresponding CSV rows
        csv_group = df[
            (df['raster_name'] == raster) &
            (df['tile_x'].astype(str).str.zfill(3) == str(tx)) &
            (df['tile_y'].astype(str).str.zfill(3) == str(ty)) &
            (df['time'] == time_period)
        ]

        if len(csv_group) == 0 or len(group) == 0:
            continue

        # Build KDTree for this tile
        geojson_coords = group[['utm_x', 'utm_y']].values
        csv_coords = csv_group[['x', 'y']].values

        tree = cKDTree(geojson_coords)
        distances, indices = tree.query(csv_coords, k=1)

        # Match if within 1 meter (should be same detection)
        for csv_idx, (dist, geo_idx) in enumerate(zip(distances, indices)):
            if dist < 1.0:  # Within 1 meter
                csv_row_idx = csv_group.index[csv_idx]
                geo_row = group.iloc[geo_idx]
                matched_data.append({
                    'csv_idx': csv_row_idx,
                    'area_m2_geojson': geo_row['area_m2'],
                    'pixel_x': geo_row['pixel_x'],
                    'pixel_y': geo_row['pixel_y']
                })

    # Create lookup dataframe
    if matched_data:
        matched_df = pd.DataFrame(matched_data).set_index('csv_idx')
        df = df.join(matched_df)
        print(f"  Matched {len(matched_df)} / {len(df)} detections with GeoJSON polygons")
    else:
        print(f"  WARNING: No matches found!")
        df['area_m2_geojson'] = np.nan
        df['pixel_x'] = np.nan
        df['pixel_y'] = np.nan
    
    print(f"Total detections: {len(df)}")
    print(f"Rivers in dataset: {df['river'].unique()}")
    
    # Filter to this river and moved boulders
    river_df = df[df['river'] == river_name].copy()
    print(f"Detections for {river_name}: {len(river_df)}")
    
    # Focus on boulders that moved (before time only, since we need both before/after)
    moved_df = river_df[
        (river_df['time'] == 'before') & 
        (river_df['status'] == 'moved')
    ].copy()
    
    print(f"Moved boulders (before): {len(moved_df)}")
    
    if len(moved_df) == 0:
        print("ERROR: No moved boulders found!")
        print("Check status column values:", river_df['status'].unique())
        return
    
    # Get corresponding after positions using match_id
    if 'match_id' in moved_df.columns:
        # Add after positions
        after_df = river_df[
            (river_df['time'] == 'after') & 
            (river_df['status'] == 'moved')
        ].copy()
        
        # Merge before and after by match_id
        verification_df = moved_df.merge(
            after_df[['match_id', 'x', 'y', 'raster_name', 'tile_x', 'tile_y',
                     'pixel_x', 'pixel_y', 'area_m2']],
            on='match_id',
            how='inner',
            suffixes=('_before', '_after')
        )

        print(f"Matched pairs: {len(verification_df)}")
    else:
        print("WARNING: No match_id column - using before positions only")
        verification_df = moved_df.copy()
        verification_df['x_after'] = np.nan
        verification_df['y_after'] = np.nan
        verification_df['raster_name_after'] = ''
        verification_df['tile_x_after'] = np.nan
        verification_df['tile_y_after'] = np.nan
        verification_df['pixel_x_after'] = np.nan
        verification_df['pixel_y_after'] = np.nan
        verification_df['area_m2_after'] = np.nan

    # Calculate interest scores
    print("\nScoring boulders by verification interest...")
    verification_df['interest_score'] = verification_df.apply(score_boulder_interest, axis=1)

    # Sort by interest score
    verification_df = verification_df.sort_values('interest_score', ascending=False)

    # Limit to max_boulders
    verification_df = verification_df.head(max_boulders)

    print(f"Selected top {len(verification_df)} boulders for verification")

    # Calculate diameter for easier interpretation (from before boulder area)
    if 'area_m2_before' in verification_df.columns:
        verification_df['diameter_m'] = np.sqrt(verification_df['area_m2_before'] * 4 / np.pi)
        verification_df['area_m2'] = verification_df['area_m2_before']  # For output
    elif 'area_m2' in verification_df.columns:
        verification_df['diameter_m'] = np.sqrt(verification_df['area_m2'] * 4 / np.pi)
    else:
        verification_df['diameter_m'] = np.nan  # Not available
        verification_df['area_m2'] = np.nan
    
    # Create clean output dataframe
    output_cols = [
        'interest_score',
        'diameter_m',
        'area_m2',
        'disp_m',
        'station_m',
        'dist_to_centerline_m',
        
        # Before location
        'raster_name' if 'raster_name_before' not in verification_df.columns else 'raster_name_before',
        'tile_x' if 'tile_x_before' not in verification_df.columns else 'tile_x_before',
        'tile_y' if 'tile_y_before' not in verification_df.columns else 'tile_y_before',
        'x' if 'x_before' not in verification_df.columns else 'x_before',
        'y' if 'y_before' not in verification_df.columns else 'y_before',
        'pixel_x_before',
        'pixel_y_before',
        
        # After location
        'raster_name_after',
        'tile_x_after',
        'tile_y_after',
        'x_after',
        'y_after',
        'pixel_x_after',
        'pixel_y_after',
        
        # Metadata
        'match_id',
        'cluster_id',
        'curvature',
    ]
    
    # Handle column name variations
    output_df = verification_df.copy()
    if 'raster_name_before' not in output_df.columns:
        output_df['raster_name_before'] = output_df['raster_name']
        output_df['tile_x_before'] = output_df['tile_x']
        output_df['tile_y_before'] = output_df['tile_y']
        output_df['x_before'] = output_df['x']
        output_df['y_before'] = output_df['y']
    
    # Select and rename columns
    final_cols = []
    for col in output_cols:
        if col in output_df.columns:
            final_cols.append(col)
    
    output_df = output_df[final_cols].copy()
    
    # Rename for clarity
    rename_map = {
        'raster_name': 'image_before',
        'raster_name_before': 'image_before',
        'raster_name_after': 'image_after',
        'tile_x': 'tile_x_before',
        'tile_y': 'tile_y_before',
        'x': 'utm_x_before',
        'y': 'utm_y_before',
        'x_before': 'utm_x_before',
        'y_before': 'utm_y_before',
        'x_after': 'utm_x_after',
        'y_after': 'utm_y_after',
    }
    output_df = output_df.rename(columns=rename_map)
    
    # Add verification columns
    output_df['verified'] = ''
    output_df['confidence'] = ''
    output_df['notes'] = ''
    
    # Reorder for manual review workflow
    final_column_order = [
        'interest_score',
        'diameter_m',
        'disp_m',
        'verified',
        'confidence',
        'notes',
        
        'image_before',
        'tile_x_before',
        'tile_y_before',
        'pixel_x_before',
        'pixel_y_before',
        'utm_x_before',
        'utm_y_before',
        
        'image_after',
        'tile_x_after',
        'tile_y_after',
        'pixel_x_after',
        'pixel_y_after',
        'utm_x_after',
        'utm_y_after',
        
        'station_m',
        'dist_to_centerline_m',
        'curvature',
        'area_m2',
        'match_id',
        'cluster_id',
    ]
    
    # Keep only columns that exist
    final_column_order = [c for c in final_column_order if c in output_df.columns]
    output_df = output_df[final_column_order]
    
    # Save to CSV
    output_df.to_csv(output_path, index=False, float_format='%.2f')
    
    print(f"\n{'='*70}")
    print(f"VERIFICATION LIST CREATED")
    print(f"{'='*70}")
    print(f"\nOutput file: {output_path}")
    print(f"Total boulders: {len(output_df)}")
    
    # Summary statistics
    if 'diameter_m' in output_df.columns and output_df['diameter_m'].notna().any():
        print(f"\nSize distribution:")
        print(f"  Mean diameter: {output_df['diameter_m'].mean():.2f} m")
        print(f"  Max diameter: {output_df['diameter_m'].max():.2f} m")
        print(f"  Min diameter: {output_df['diameter_m'].min():.2f} m")
    else:
        print(f"\nSize data: Not available")
    
    print(f"\nDisplacement distribution:")
    print(f"  Mean: {output_df['disp_m'].mean():.2f} m")
    print(f"  Median: {output_df['disp_m'].median():.2f} m")
    print(f"  Max: {output_df['disp_m'].max():.2f} m")
    
    print(f"\nInterest score range: {output_df['interest_score'].min():.0f} - {output_df['interest_score'].max():.0f}")
    
    # Count unique images
    n_before_images = output_df['image_before'].nunique()
    n_after_images = output_df['image_after'].nunique() if 'image_after' in output_df.columns else 0
    print(f"\nImages to review:")
    print(f"  Before: {n_before_images} unique tiles")
    if n_after_images > 0:
        print(f"  After: {n_after_images} unique tiles")
    
    print(f"\n{'='*70}")
    print(f"INSTRUCTIONS FOR MANUAL VERIFICATION")
    print(f"{'='*70}")
    print("""
RECOMMENDED METHOD: Use QGIS with GeoJSON layers
   a. Load verification_points_before.geojson (blue points)
   b. Load verification_points_after.geojson (red points)
   c. Load verification_points_movement.geojson (movement arrows)
   d. Load before/after imagery as raster layers
   e. Use "Identify Features" tool to click points
   f. Navigate to the UTM coordinates shown in attributes
   g. Visually compare boulder before/after

ALTERNATIVE: Manual CSV review
1. Open the CSV in Excel or LibreOffice
2. For each row:
   a. Use QGIS "Go to XY" with utm_x_before, utm_y_before
   b. Visually locate boulder in before imagery
   c. Use "Go to XY" with utm_x_after, utm_y_after
   d. Visually locate boulder in after imagery
   e. Confirm movement matches disp_m distance

3. Fill in verification columns:
   - verified: YES/NO/UNCERTAIN
   - confidence: HIGH/MEDIUM/LOW
   - notes: Any observations (e.g., "partially buried", "shadow issue")

4. Red flags (might be false positives):
   - Very large displacement (>20m)
   - Different shape before/after
   - Shadow that looks like boulder
   - Appears/disappears due to vegetation/water changes

5. Save the CSV with your annotations!
    """)
    
    # Create a quick reference guide
    guide_path = output_path.parent / f"{output_path.stem}_GUIDE.txt"
    with open(guide_path, 'w') as f:
        f.write(f"VERIFICATION GUIDE FOR {river_name.upper()}\n")
        f.write(f"{'='*70}\n\n")
        f.write(f"CSV file: {output_path.name}\n")
        f.write(f"Total boulders to verify: {len(output_df)}\n\n")
        f.write("RECOMMENDED WORKFLOW (using QGIS):\n")
        f.write("1. Load verification GeoJSON layers:\n")
        f.write("   - verification_points_before.geojson\n")
        f.write("   - verification_points_after.geojson\n")
        f.write("   - verification_points_movement.geojson\n")
        f.write("2. Load before/after imagery as raster layers\n")
        f.write("3. Click on points to see attributes (UTM coords, image names)\n")
        f.write("4. Navigate to UTM coordinates to verify movement\n")
        f.write("5. Mark 'verified' in CSV: YES/NO/UNCERTAIN\n")
        f.write("6. Mark 'confidence': HIGH/MEDIUM/LOW\n")
        f.write("7. Add 'notes' if needed\n\n")
        f.write("IMAGE PATHS:\n")
        f.write(f"  Before images typically in: 02_data/raw/imagery/{river_name.lower()}/before/\n")
        f.write(f"  After images typically in: 02_data/raw/imagery/{river_name.lower()}/after/\n\n")
        f.write("COORDINATE SYSTEM:\n")
        f.write("  - UTM Zone 17N (EPSG:32617)\n")
        f.write("  - utm_x_before/after: Easting in meters\n")
        f.write("  - utm_y_before/after: Northing in meters\n\n")
        f.write("VIEWING IN QGIS:\n")
        f.write("  1. Load the GeoJSON layers and imagery\n")
        f.write("  2. Ensure CRS is set to EPSG:32617 (UTM 17N)\n")
        f.write("  3. Use 'Go to XY' tool with UTM coordinates\n")
        f.write("  4. Or click on verification points to navigate\n\n")
        f.write("EXPECTED RESULTS:\n")
        f.write("  - High score boulders (>150): Should be very obvious\n")
        f.write("  - Medium score (100-150): Might need careful inspection\n")
        f.write("  - Lower score (<100): Could be challenging\n")
        f.write("  - Aim for >80% verification rate on high-score boulders\n")
    
    print(f"Guide file created: {guide_path}\n")
    
    return output_df


def main():
    parser = argparse.ArgumentParser(
        description='Create manual verification list for boulder movement',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Example usage:
  python create_verification_list.py \\
      --river Linville \\
      --processed_csv ../analysis_outputs/linville/boulder_detections_processed.csv \\
      --output ../analysis_outputs/linville/verification_list.csv \\
      --max_boulders 100

The script will:
  1. Load processed boulder detections
  2. Filter to moved boulders
  3. Score by size, displacement, and quality
  4. Export top N to CSV with image locations
  5. Create a verification guide
        """
    )
    
    parser.add_argument(
        '--river',
        type=str,
        required=True,
        help='River name (e.g., Linville, Pigeon)'
    )
    
    parser.add_argument(
        '--processed_csv',
        type=Path,
        required=True,
        help='Path to boulder_detections_processed.csv'
    )

    parser.add_argument(
        '--geojson',
        type=Path,
        required=True,
        help='Path to merged GeoJSON file with polygon geometries'
    )

    parser.add_argument(
        '--output',
        type=Path,
        required=True,
        help='Path to output verification CSV'
    )

    parser.add_argument(
        '--max_boulders',
        type=int,
        default=100,
        help='Maximum number of boulders to include (default: 100)'
    )

    args = parser.parse_args()

    # Validate inputs
    if not args.processed_csv.exists():
        parser.error(f"Processed CSV not found: {args.processed_csv}")

    if not args.geojson.exists():
        parser.error(f"GeoJSON file not found: {args.geojson}")

    # Create output directory if needed
    args.output.parent.mkdir(parents=True, exist_ok=True)

    # Run
    create_verification_list(
        csv_path=args.processed_csv,
        geojson_path=args.geojson,
        output_path=args.output,
        river_name=args.river,
        max_boulders=args.max_boulders
    )


if __name__ == '__main__':
    main()
