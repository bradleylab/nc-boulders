#!/usr/bin/env python3
"""Merge GeoJSON files for a single river."""

import sys
import json
import glob
import os
from pathlib import Path

if len(sys.argv) < 2:
    print("Usage: python merge_single_river.py <RiverName>")
    sys.exit(1)

river_name = sys.argv[1]
river_lower = river_name.lower()

RESULTS_DIR = Path(__file__).parent.parent / "results"
results_dir = RESULTS_DIR / river_lower
out_path = results_dir / f"{river_lower}_boulders_merged.geojson"

if not results_dir.exists():
    print(f"Error: Results directory does not exist: {results_dir}")
    sys.exit(1)

files = sorted(glob.glob(str(results_dir / "*_boulders.geojson")))
files = [f for f in files if not f.endswith("_merged.geojson")]

print(f"Found {len(files)} per-tile GeoJSON files for {river_name}")

if not files:
    print(f"No GeoJSON files to merge!")
    sys.exit(1)

merged = {"type": "FeatureCollection", "features": []}

for fpath in files:
    base = os.path.basename(fpath)
    if base.endswith("_boulders.geojson"):
        raster_name = base.replace("_boulders.geojson", ".tif")
    else:
        raster_name = base

    stem = raster_name.replace(".tif", "")
    parts = stem.split("_")

    if len(parts) >= 4:
        river = parts[0]
        time = parts[1]
        tile_x = parts[2]
        tile_y = parts[3]
    else:
        river = time = tile_x = tile_y = None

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

print(f"Total merged features: {len(merged['features'])}")

with open(out_path, "w") as f:
    json.dump(merged, f)

print(f"Written to {out_path}")
