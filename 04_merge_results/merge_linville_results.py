#!/usr/bin/env python3
import json
import glob
import os
from pathlib import Path

RESULTS_DIR = Path("../results/linville")
OUT_PATH = Path("../results/linville/linville_boulders_merged.geojson")


def parse_name(fname):
    """
    Parse names like 'Linville_before_008_042_boulders.geojson'
    or 'Linville_after_008_042_boulders.geojson'.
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


def main():
    files = sorted(glob.glob(str(RESULTS_DIR / "*.geojson")))
    print(f"Found {len(files)} per-tile GeoJSON files in {RESULTS_DIR}")

    merged = {
        "type": "FeatureCollection",
        "features": [],
    }

    for fpath in files:
        river, time, tile_x, tile_y, raster_name = parse_name(fpath)
        print(f"Merging {fpath} ({raster_name})")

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

    with open(OUT_PATH, "w") as f:
        json.dump(merged, f)

    print(f"Written merged FeatureCollection to {OUT_PATH}")


if __name__ == "__main__":
    main()
