#!/usr/bin/env python3
"""
Download existing Linville detection results from Picterra as GeoJSON.
Inference has already been run; detections are visible as layers in the UI.
"""

import os
import json
from pathlib import Path
from picterra import APIClient

FOLDER_ID = "f0e10172-ced4-48ac-b342-e1fa36f43f51"
DETECTOR_ID = "2f23f345-394c-4174-81bf-675d3b2af1e3"
OUTPUT_DIR = Path("../results/linville")

def get_linville_rasters(client, folder_id):
    """Return all rasters in folder whose name starts with 'Linville_'."""
    all_rasters = []
    page = client.list_rasters(folder_id=folder_id, search_string="Linville_")
    while page is not None:
        all_rasters.extend(page)
        page = page.next()

    return [r for r in all_rasters if r.get("name", "").startswith("Linville_")]


def download_detections_for_raster(client, raster, out_dir: Path):
    """
    Download all detection layers for a raster as GeoJSON.

    Each raster may have multiple detection layers (one per class).
    We merge all layers into a single GeoJSON file per raster.
    """
    raster_id = raster["id"]
    raster_name = raster["name"]

    # Output path: remove .tif extension and add _boulders.geojson
    base_name = raster_name.replace(".tif", "")
    out_path = out_dir / f"{base_name}_boulders.geojson"

    # Skip if already downloaded
    if out_path.exists():
        print(f"  Already exists, skipping")
        return "skipped"

    # List all vector layers for this raster created by our detector
    layers_page = client.list_raster_vector_layers(
        raster_id=raster_id,
        detector_id=DETECTOR_ID
    )

    layers = list(layers_page)

    if not layers:
        print(f"  No detection layers found")
        return "no_layers"

    # Merge all layers into one FeatureCollection
    merged = {
        "type": "FeatureCollection",
        "features": []
    }

    total_features = 0
    layer_info = []

    for layer in layers:
        layer_id = layer["id"]
        layer_name = layer["name"]
        layer_count = layer.get("count", 0)

        if layer_count == 0:
            continue  # Skip empty layers

        # Download this layer to a temp file
        temp_path = out_dir / f"_temp_{layer_id}.geojson"

        try:
            client.download_vector_layer_to_file(layer_id, str(temp_path))

            # Read and merge features
            with open(temp_path, "r") as f:
                layer_data = json.load(f)

            features = layer_data.get("features", [])

            # Add class_name property to each feature
            for feat in features:
                props = feat.setdefault("properties", {})
                props["class_name"] = layer_name
                merged["features"].append(feat)

            total_features += len(features)
            layer_info.append(f"{layer_name}:{len(features)}")

            # Clean up temp file
            temp_path.unlink()

        except Exception as e:
            print(f"  Error downloading layer {layer_name}: {e}")
            if temp_path.exists():
                temp_path.unlink()

    if total_features == 0:
        print(f"  No features found in any layer")
        return "no_features"

    # Write merged GeoJSON
    with open(out_path, "w") as f:
        json.dump(merged, f)

    layer_summary = ", ".join(layer_info)
    print(f"  ✓ Downloaded {total_features} features ({layer_summary}) -> {out_path.name}")
    return "success"


def main():
    if "PICTERRA_API_KEY" not in os.environ:
        raise RuntimeError("PICTERRA_API_KEY is not set")

    OUTPUT_DIR.mkdir(exist_ok=True)

    client = APIClient()

    print(f"Fetching Linville rasters from Picterra...")
    rasters = get_linville_rasters(client, FOLDER_ID)
    print(f"Found {len(rasters)} Linville rasters in folder {FOLDER_ID}\n")

    if not rasters:
        print("No Linville rasters found!")
        return

    # Track statistics
    stats = {
        "success": 0,
        "skipped": 0,
        "no_layers": 0,
        "no_features": 0,
        "error": 0
    }

    for i, r in enumerate(rasters, 1):
        name = r["name"]
        print(f"[{i}/{len(rasters)}] {name}")
        try:
            result = download_detections_for_raster(client, r, OUTPUT_DIR)
            stats[result] = stats.get(result, 0) + 1
        except Exception as e:
            print(f"  ✗ Error: {e}")
            stats["error"] += 1

    print(f"\n{'='*60}")
    print(f"Summary:")
    print(f"  Total rasters: {len(rasters)}")
    print(f"  Successfully downloaded: {stats['success']}")
    print(f"  Already existed: {stats['skipped']}")
    print(f"  No detection layers: {stats['no_layers']}")
    print(f"  No features: {stats['no_features']}")
    print(f"  Errors: {stats['error']}")
    print(f"\nResults saved to: {OUTPUT_DIR}/")
    print(f"{'='*60}")


if __name__ == "__main__":
    main()
