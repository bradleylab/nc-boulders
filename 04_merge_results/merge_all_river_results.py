#!/usr/bin/env python3
"""
Merge individual per-tile GeoJSON files into a single merged GeoJSON for each river.
"""

import json
import glob
import os
from pathlib import Path

RESULTS_BASE = Path("../results")

# Rivers to merge (Linville already done)
RIVERS = ["Cane", "Catawba", "Green", "NorthToe", "Pigeon", "SouthToe", "Wilson"]


def parse_name(fname):
    """
    Parse names like 'Cane_before_008_042_boulders.geojson'
    or 'Cane_after_008_042_boulders.geojson'.
    Returns (river, time, tile_x, tile_y, raster_name).
    """
    base = os.path.basename(fname)
    if base.endswith("_boulders.geojson"):
        raster_name = base.replace("_boulders.geojson", ".tif")
    else:
        raster_name = base

    # Strip suffix and split parts
    stem = raster_name.replace(".tif", "")
    parts = stem.split("_")
    # Expected: [river, time, xxx, yyy]
    if len(parts) < 4:
        return None, None, None, None, raster_name

    river = parts[0]
    time = parts[1]
    tile_x = parts[2]
    tile_y = parts[3]

    return river, time, tile_x, tile_y, raster_name


def merge_river(river_name):
    """Merge all GeoJSON files for a single river."""
    print(f"\n{'='*70}")
    print(f"Merging {river_name.upper()}")
    print(f"{'='*70}")

    results_dir = RESULTS_BASE / river_name.lower()
    out_path = results_dir / f"{river_name.lower()}_boulders_merged.geojson"

    if not results_dir.exists():
        print(f"Results directory does not exist: {results_dir}")
        return {"river": river_name, "files": 0, "features": 0}

    files = sorted(glob.glob(str(results_dir / "*_boulders.geojson")))

    # Exclude already-merged files
    files = [f for f in files if not f.endswith("_merged.geojson")]

    print(f"Found {len(files)} per-tile GeoJSON files in {results_dir}")

    if not files:
        print(f"No GeoJSON files to merge!")
        return {"river": river_name, "files": 0, "features": 0}

    merged = {
        "type": "FeatureCollection",
        "features": [],
    }

    for fpath in files:
        river, time, tile_x, tile_y, raster_name = parse_name(fpath)
        print(f"  Merging {os.path.basename(fpath)} ({raster_name})")

        with open(fpath, "r") as f:
            data = json.load(f)

        feats = data.get("features", [])
        for feat in feats:
            props = feat.setdefault("properties", {})
            props["raster_name"] = raster_name
            props["river"] = river
            props["time"] = time
            props["tile_x"] = tile_x
            props["tile_y"] = tile_y
            merged["features"].append(feat)

    print(f"\nTotal merged features: {len(merged['features'])}")

    with open(out_path, "w") as f:
        json.dump(merged, f)

    print(f"Written merged FeatureCollection to {out_path}")

    return {
        "river": river_name,
        "files": len(files),
        "features": len(merged["features"])
    }


def main():
    all_stats = []

    for river in RIVERS:
        river_stats = merge_river(river)
        all_stats.append(river_stats)

    # Print overall summary
    print(f"\n{'='*70}")
    print(f"OVERALL SUMMARY")
    print(f"{'='*70}")

    for stats in all_stats:
        print(f"{stats['river']:12s}: {stats['features']:6d} features from {stats['files']:4d} files")

    total_features = sum(s['features'] for s in all_stats)
    total_files = sum(s['files'] for s in all_stats)

    print(f"\nTotal: {total_features} features merged from {total_files} files")
    print(f"{'='*70}")


if __name__ == "__main__":
    main()
