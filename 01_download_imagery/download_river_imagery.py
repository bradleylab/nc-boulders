#!/usr/bin/env python3
"""
Download NC ImageServer tiles for river buffers, filtered by polygon intersection.
Only downloads tiles that actually overlap the river polygon.
"""

import os
import math
import json
import subprocess
import requests
import geopandas as gpd
from pathlib import Path
from shapely.geometry import box
import time

# Configuration
SERVERS = {
    "2018": "https://services.nconemap.gov/secure/rest/services/Imagery/Orthoimagery_2018/ImageServer",
    "2019": "https://services.nconemap.gov/secure/rest/services/Imagery/Orthoimagery_2019/ImageServer",
    "2025": "https://services.nconemap.gov/secure/rest/services/Imagery/Orthoimagery_Helene_2025/ImageServer"
}

# Map rivers to imagery years (before/after Helene)
# Update these based on your Data_Sources_by_River.xlsx
RIVER_YEARS = {
    "Cane": {"before": "2018", "after": "2025"},
    "CaneHW": {"before": "2018", "after": "2025"},
    "Catawba": {"before": "2018", "after": "2025"},
    "Green": {"before": "2019", "after": "2025"},
    "Linville": {"before": "2018", "after": "2025"},
    "NorthToe": {"before": "2018", "after": "2025"},
    "Pigeon": {"before": "2019", "after": "2025"},
    "SouthToe": {"before": "2018", "after": "2025"},
    "Wilson": {"before": "2018", "after": "2025"},
}

# Tile size in feet (NC StatePlane units)
TILE_SIZE = 2048  # ~680m at 6-inch resolution
MAX_PIXELS = 4096  # ImageServer export limit

# Directories
BASE_DIR = Path("..")
MASK_DIR = BASE_DIR / "masks"
OUTPUT_DIR = BASE_DIR / "river_imagery"


def get_tile_bboxes(bbox, tile_size):
    """Generate tile bounding boxes within a larger bbox."""
    xmin, ymin, xmax, ymax = bbox
    x_tiles = math.ceil((xmax - xmin) / tile_size)
    y_tiles = math.ceil((ymax - ymin) / tile_size)
    
    tiles = []
    for i in range(x_tiles):
        for j in range(y_tiles):
            x0 = xmin + i * tile_size
            y0 = ymin + j * tile_size
            x1 = min(x0 + tile_size, xmax)
            y1 = min(y0 + tile_size, ymax)
            tiles.append((i, j, x0, y0, x1, y1))
    return tiles


def tile_intersects_polygon(tile_bbox, polygon):
    """Check if a tile bounding box intersects the river polygon."""
    x0, y0, x1, y1 = tile_bbox
    tile_geom = box(x0, y0, x1, y1)
    return tile_geom.intersects(polygon)


def download_tile(server_url, bbox, output_path):
    """Download a single tile from ImageServer."""
    x0, y0, x1, y1 = bbox
    
    params = {
        "bbox": f"{x0},{y0},{x1},{y1}",
        "bboxSR": "6543",  # NC StatePlane feet
        "imageSR": "6543",
        "size": f"{MAX_PIXELS},{MAX_PIXELS}",
        "format": "tiff",
        "f": "pjson"
    }
    
    try:
        # Step 1: Get the TIFF URL
        response = requests.get(f"{server_url}/exportImage", params=params, timeout=30)
        response.raise_for_status()
        data = response.json()
        
        href = data.get("href")
        if not href:
            print(f"  ⚠️  No href returned for tile {output_path.name}")
            return False
        
        # Step 2: Download the TIFF
        tiff_response = requests.get(href, timeout=60)
        tiff_response.raise_for_status()
        
        with open(output_path, "wb") as f:
            f.write(tiff_response.content)
        
        # Check if file is valid (not too small)
        if output_path.stat().st_size < 10000:  # Less than 10KB probably means error
            print(f"  ⚠️  Tile {output_path.name} is suspiciously small, may be empty")
            output_path.unlink()  # Delete it
            return False
        
        return True
        
    except Exception as e:
        print(f"  ❌ Error downloading tile: {e}")
        return False


def process_river(river_name, mask_path, years):
    """Download and process imagery for one river."""
    print(f"\n{'='*60}")
    print(f"Processing: {river_name}")
    print(f"{'='*60}")
    
    # Load the polygon
    gdf = gpd.read_file(mask_path)
    if gdf.crs.to_epsg() != 6543:
        print(f"  Reprojecting from {gdf.crs} to EPSG:6543...")
        gdf = gdf.to_crs(epsg=6543)
    
    polygon = gdf.geometry.unary_union
    bbox = gdf.total_bounds  # [xmin, ymin, xmax, ymax]
    
    print(f"  Bounding box: {bbox}")
    
    # Process both before and after imagery
    for period, year in years.items():
        print(f"\n  [{period.upper()} - {year}]")
        
        server_url = SERVERS[year]
        output_dir = OUTPUT_DIR / river_name / period
        output_dir.mkdir(parents=True, exist_ok=True)
        
        # Generate all possible tiles
        all_tiles = get_tile_bboxes(bbox, TILE_SIZE)
        print(f"    Total tiles in bbox: {len(all_tiles)}")
        
        # Filter to only intersecting tiles
        tiles_to_download = [
            (i, j, x0, y0, x1, y1) 
            for i, j, x0, y0, x1, y1 in all_tiles
            if tile_intersects_polygon((x0, y0, x1, y1), polygon)
        ]
        print(f"    Tiles intersecting polygon: {len(tiles_to_download)}")
        
        # Download tiles
        success_count = 0
        for idx, (i, j, x0, y0, x1, y1) in enumerate(tiles_to_download, 1):
            tile_name = f"tile_{i:03d}_{j:03d}.tif"
            output_path = output_dir / tile_name
            
            if output_path.exists():
                print(f"    [{idx}/{len(tiles_to_download)}] ⏭️  {tile_name} (exists)")
                success_count += 1
                continue
            
            print(f"    [{idx}/{len(tiles_to_download)}] ⬇️  {tile_name}", end=" ")
            
            if download_tile(server_url, (x0, y0, x1, y1), output_path):
                print("✅")
                success_count += 1
            else:
                print("❌")
            
            # Be nice to the server
            time.sleep(0.2)
        
        print(f"    Downloaded: {success_count}/{len(tiles_to_download)} tiles")


def create_mosaics():
    """Optional: Create mosaics for each river/period."""
    print(f"\n{'='*60}")
    print("Creating mosaics (optional)")
    print(f"{'='*60}")
    
    for river_dir in OUTPUT_DIR.iterdir():
        if not river_dir.is_dir():
            continue
        
        for period_dir in river_dir.iterdir():
            if not period_dir.is_dir():
                continue
            
            tiles = list(period_dir.glob("tile_*.tif"))
            if not tiles:
                print(f"  ⚠️  No tiles found in {period_dir}")
                continue
            
            mosaic_path = period_dir / "mosaic.tif"
            print(f"  Creating {mosaic_path}...")
            
            cmd = ["gdal_merge.py", "-o", str(mosaic_path)] + [str(t) for t in tiles]
            subprocess.run(cmd, check=True)
            
            # Optionally clip to exact polygon
            mask_path = MASK_DIR / f"{river_dir.name}_buffer.geojson"
            if mask_path.exists():
                clipped_path = period_dir / "mosaic_clipped.tif"
                print(f"  Clipping to polygon...")
                subprocess.run([
                    "gdalwarp", "-cutline", str(mask_path), 
                    "-crop_to_cutline", str(mosaic_path), str(clipped_path)
                ], check=True)


def main():
    """Main entry point."""
    print("NC River Imagery Downloader")
    print("="*60)
    
    # Check dependencies
    try:
        subprocess.run(["gdal_merge.py", "--help"], 
                      stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    except:
        print("⚠️  Warning: gdal_merge.py not found. Mosaic creation will fail.")
    
    # Process each river
    for river_name, years in RIVER_YEARS.items():
        mask_path = MASK_DIR / f"{river_name}_buffer.geojson"
        
        if not mask_path.exists():
            print(f"⚠️  Skipping {river_name}: mask file not found")
            continue
        
        process_river(river_name, mask_path, years)
    
    # Optionally create mosaics
    response = input("\nCreate mosaics? (y/n): ")
    if response.lower() == 'y':
        create_mosaics()
    
    print("\n✅ Done!")


if __name__ == "__main__":
    main()
