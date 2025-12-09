#!/usr/bin/env python3
"""
Create a GeoJSON point layer from verification list for easy viewing in QGIS.

This creates before/after point pairs with lines showing movement vectors,
making it easy to visually inspect boulder movements in QGIS.

Usage:
    python create_verification_layer.py \\
        --verification_csv verification_list.csv \\
        --output verification_points.geojson \\
        --crs EPSG:32617
"""

import argparse
import pandas as pd
import geopandas as gpd
from shapely.geometry import Point, LineString
from pathlib import Path


def create_verification_layer(csv_path, output_path, crs='EPSG:32617'):
    """
    Create GeoJSON layer from verification CSV.
    
    Creates:
    - Before points (blue)
    - After points (red)
    - Movement vectors (lines)
    
    Args:
        csv_path: Path to verification CSV
        output_path: Path to output GeoJSON
        crs: Coordinate reference system
    """
    print(f"\nCreating verification layer from: {csv_path}")
    
    # Load CSV
    df = pd.read_csv(csv_path)
    print(f"Loaded {len(df)} boulders")
    
    # Create before points
    before_points = []
    after_points = []
    movement_lines = []
    
    for idx, row in df.iterrows():
        # Before point
        if pd.notna(row['utm_x_before']) and pd.notna(row['utm_y_before']):
            before_points.append({
                'geometry': Point(row['utm_x_before'], row['utm_y_before']),
                'id': idx,
                'time': 'before',
                'diameter_m': row.get('diameter_m', 'N/A'),
                'disp_m': row['disp_m'],
                'interest_score': row['interest_score'],
                'image': row['image_before'],
                'utm_x': row['utm_x_before'],
                'utm_y': row['utm_y_before'],
                'verified': row.get('verified', ''),
                'confidence': row.get('confidence', ''),
                'notes': row.get('notes', '')
            })

        # After point
        if pd.notna(row.get('utm_x_after')) and pd.notna(row.get('utm_y_after')):
            after_points.append({
                'geometry': Point(row['utm_x_after'], row['utm_y_after']),
                'id': idx,
                'time': 'after',
                'diameter_m': row.get('diameter_m', 'N/A'),
                'disp_m': row['disp_m'],
                'interest_score': row['interest_score'],
                'image': row.get('image_after', ''),
                'utm_x': row['utm_x_after'],
                'utm_y': row['utm_y_after'],
                'verified': row.get('verified', ''),
                'confidence': row.get('confidence', ''),
                'notes': row.get('notes', '')
            })

            # Movement line
            if pd.notna(row['utm_x_before']) and pd.notna(row['utm_y_before']):
                movement_lines.append({
                    'geometry': LineString([
                        (row['utm_x_before'], row['utm_y_before']),
                        (row['utm_x_after'], row['utm_y_after'])
                    ]),
                    'id': idx,
                    'diameter_m': row.get('diameter_m', 'N/A'),
                    'disp_m': row['disp_m'],
                    'interest_score': row['interest_score'],
                    'verified': row.get('verified', ''),
                    'confidence': row.get('confidence', ''),
                })
    
    # Create GeoDataFrames
    gdf_before = gpd.GeoDataFrame(before_points, crs=crs)
    gdf_after = gpd.GeoDataFrame(after_points, crs=crs)
    gdf_movement = gpd.GeoDataFrame(movement_lines, crs=crs)
    
    # Combine all into one file with different layers
    # Save separately for now
    base_path = output_path.parent / output_path.stem
    
    before_path = base_path.parent / f"{base_path.name}_before.geojson"
    after_path = base_path.parent / f"{base_path.name}_after.geojson"
    movement_path = base_path.parent / f"{base_path.name}_movement.geojson"
    
    gdf_before.to_file(before_path, driver='GeoJSON')
    print(f"Created before points: {before_path}")
    
    if len(gdf_after) > 0:
        gdf_after.to_file(after_path, driver='GeoJSON')
        print(f"Created after points: {after_path}")
    
    if len(gdf_movement) > 0:
        gdf_movement.to_file(movement_path, driver='GeoJSON')
        print(f"Created movement vectors: {movement_path}")
    
    # Create QGIS style files (.qml)
    create_qgis_styles(before_path, after_path, movement_path)
    
    print("\nQGIS Workflow:")
    print("1. Load all three layers:")
    print(f"   - {before_path.name} (blue circles)")
    print(f"   - {after_path.name} (red circles)")
    print(f"   - {movement_path.name} (arrows)")
    print("2. Load before/after imagery as raster layers")
    print("3. Ensure project CRS is EPSG:32617 (UTM 17N)")
    print("4. Use 'Identify Features' tool to click on points")
    print("5. See UTM coordinates, displacement, and image names in attributes")
    print("6. Navigate to UTM coordinates to visually verify movement")
    print("7. Update verification CSV with results (verified, confidence, notes)")


def create_qgis_styles(before_path, after_path, movement_path):
    """Create QGIS .qml style files for pretty visualization."""
    
    # Before points style (blue circles)
    before_style = """<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.28.0">
  <renderer-v2 type="singleSymbol">
    <symbols>
      <symbol type="marker" name="0">
        <layer class="SimpleMarker">
          <prop k="color" v="0,0,255,255"/>
          <prop k="size" v="3"/>
          <prop k="outline_color" v="255,255,255,255"/>
          <prop k="outline_width" v="0.5"/>
        </layer>
      </symbol>
    </symbols>
  </renderer-v2>
  <labeling type="simple">
    <settings>
      <text-style fontFamily="Arial" fontSize="10" textColor="0,0,255,255">
        <text-format>
          <![CDATA[concat('ID:', "id", '\\n', round("diameter_m",1), 'm')]]>
        </text-format>
      </text-style>
    </settings>
  </labeling>
</qgis>
"""
    
    # After points style (red circles)
    after_style = """<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.28.0">
  <renderer-v2 type="singleSymbol">
    <symbols>
      <symbol type="marker" name="0">
        <layer class="SimpleMarker">
          <prop k="color" v="255,0,0,255"/>
          <prop k="size" v="3"/>
          <prop k="outline_color" v="255,255,255,255"/>
          <prop k="outline_width" v="0.5"/>
        </layer>
      </symbol>
    </symbols>
  </renderer-v2>
</qgis>
"""
    
    # Movement lines style (arrows)
    movement_style = """<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis version="3.28.0">
  <renderer-v2 type="singleSymbol">
    <symbols>
      <symbol type="line" name="0">
        <layer class="SimpleLine">
          <prop k="line_color" v="255,128,0,255"/>
          <prop k="line_width" v="0.8"/>
        </layer>
        <layer class="MarkerLine">
          <prop k="marker_placement" v="lastvertex"/>
          <symbol type="marker" name="arrow">
            <layer class="SimpleMarker">
              <prop k="name" v="triangle"/>
              <prop k="color" v="255,128,0,255"/>
              <prop k="size" v="2"/>
            </layer>
          </symbol>
        </layer>
      </symbol>
    </symbols>
  </renderer-v2>
</qgis>
"""
    
    # Save styles
    with open(before_path.with_suffix('.qml'), 'w') as f:
        f.write(before_style)
    
    with open(after_path.with_suffix('.qml'), 'w') as f:
        f.write(after_style)
    
    with open(movement_path.with_suffix('.qml'), 'w') as f:
        f.write(movement_style)
    
    print(f"Created QGIS style files (.qml)")


def main():
    parser = argparse.ArgumentParser(
        description='Create GeoJSON verification layer for QGIS',
        formatter_class=argparse.RawDescriptionHelpFormatter
    )
    
    parser.add_argument(
        '--verification_csv',
        type=Path,
        required=True,
        help='Path to verification CSV'
    )
    
    parser.add_argument(
        '--output',
        type=Path,
        required=True,
        help='Base path for output GeoJSON files'
    )
    
    parser.add_argument(
        '--crs',
        type=str,
        default='EPSG:32617',
        help='Coordinate reference system (default: EPSG:32617 = UTM 17N)'
    )
    
    args = parser.parse_args()
    
    if not args.verification_csv.exists():
        parser.error(f"Verification CSV not found: {args.verification_csv}")
    
    create_verification_layer(
        csv_path=args.verification_csv,
        output_path=args.output,
        crs=args.crs
    )


if __name__ == '__main__':
    main()
