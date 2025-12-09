#!/usr/bin/env python3
"""
Download detection results for all rivers (except Linville) from Picterra as GeoJSON.
PARALLEL VERSION - downloads multiple rasters concurrently for speed.
"""

import os
import json
from pathlib import Path
from picterra import APIClient
from concurrent.futures import ThreadPoolExecutor, as_completed
import threading

FOLDER_ID = "f0e10172-ced4-48ac-b342-e1fa36f43f51"
DETECTOR_ID = "2f23f345-394c-4174-81bf-675d3b2af1e3"
RESULTS_BASE = Path("../results")

# Rivers to download (Linville already done)
RIVERS = ["Cane", "Catawba", "Green", "NorthToe", "Pigeon", "SouthToe", "Wilson"]

# Thread-local storage for API clients (not thread-safe to share)
thread_local = threading.local()


def get_client():
    """Get thread-local API client."""
    if not hasattr(thread_local, "client"):
        thread_local.client = APIClient()
    return thread_local.client


def get_river_rasters(river_name):
    """Return all rasters in folder whose name starts with '{river_name}_'."""
    client = get_client()
    all_rasters = []
    search_string = f"{river_name}_"
    page = client.list_rasters(folder_id=FOLDER_ID, search_string=search_string)
    while page is not None:
        all_rasters.extend(page)
        page = page.next()

    return [r for r in all_rasters if r.get("name", "").startswith(search_string)]


def download_detections_for_raster(raster, out_dir: Path):
    """
    Download all detection layers for a raster as GeoJSON.
    Returns (raster_name, status, feature_count).
    """
    client = get_client()

    raster_id = raster["id"]
    raster_name = raster["name"]

    # Output path: remove .tif extension and add _boulders.geojson
    base_name = raster_name.replace(".tif", "")
    out_path = out_dir / f"{base_name}_boulders.geojson"

    # Skip if already downloaded
    if out_path.exists():
        return (raster_name, "skipped", 0)

    # List all vector layers for this raster created by our detector
    try:
        layers_page = client.list_raster_vector_layers(
            raster_id=raster_id,
            detector_id=DETECTOR_ID
        )
        layers = list(layers_page)
    except Exception as e:
        return (raster_name, "error", 0)

    if not layers:
        return (raster_name, "no_layers", 0)

    # Merge all layers into one FeatureCollection
    merged = {
        "type": "FeatureCollection",
        "features": []
    }

    total_features = 0

    for layer in layers:
        layer_id = layer["id"]
        layer_name = layer["name"]
        layer_count = layer.get("count", 0)

        if layer_count == 0:
            continue

        # Download this layer to a temp file
        temp_path = out_dir / f"_temp_{layer_id}.geojson"

        try:
            client.download_vector_layer_to_file(layer_id, str(temp_path))

            # Read and merge features
            with open(temp_path, "r") as f:
                layer_data = json.load(f)

            features = layer_data.get("features", [])

            # Only include boulder features, skip down_tree
            if layer_name.lower() != "boulder":
                continue

            # Add class_name property to each feature
            for feat in features:
                props = feat.setdefault("properties", {})
                props["class_name"] = layer_name
                merged["features"].append(feat)

            total_features += len(features)

            # Clean up temp file
            temp_path.unlink()

        except Exception as e:
            if temp_path.exists():
                temp_path.unlink()
            continue

    if total_features == 0:
        return (raster_name, "no_features", 0)

    # Write merged GeoJSON
    with open(out_path, "w") as f:
        json.dump(merged, f)

    return (raster_name, "success", total_features)


def download_river(river_name, max_workers=10):
    """Download all detections for a single river using parallel workers."""
    print(f"\n{'='*70}")
    print(f"Processing {river_name.upper()}")
    print(f"{'='*70}")

    # Create output directory for this river
    out_dir = RESULTS_BASE / river_name.lower()
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"Fetching {river_name} rasters from Picterra...")
    rasters = get_river_rasters(river_name)
    print(f"Found {len(rasters)} {river_name} rasters")
    print(f"Downloading with {max_workers} parallel workers...\n")

    if not rasters:
        print(f"No {river_name} rasters found!")
        return {
            "river": river_name,
            "total": 0,
            "success": 0,
            "skipped": 0,
            "no_layers": 0,
            "no_features": 0,
            "error": 0
        }

    # Track statistics
    stats = {
        "river": river_name,
        "total": len(rasters),
        "success": 0,
        "skipped": 0,
        "no_layers": 0,
        "no_features": 0,
        "error": 0
    }

    # Download in parallel
    with ThreadPoolExecutor(max_workers=max_workers) as executor:
        # Submit all downloads
        future_to_raster = {
            executor.submit(download_detections_for_raster, r, out_dir): r
            for r in rasters
        }

        # Process results as they complete
        completed = 0
        for future in as_completed(future_to_raster):
            raster = future_to_raster[future]
            completed += 1

            try:
                name, status, feature_count = future.result()
                stats[status] = stats.get(status, 0) + 1

                if status == "success":
                    print(f"[{completed}/{len(rasters)}] ✓ {name}: {feature_count} features")
                elif status == "skipped":
                    if completed % 50 == 0:  # Print every 50th skip to reduce output
                        print(f"[{completed}/{len(rasters)}] Skipped {completed} files...")
                elif status == "error":
                    print(f"[{completed}/{len(rasters)}] ✗ {name}: error")

            except Exception as e:
                print(f"[{completed}/{len(rasters)}] ✗ {raster['name']}: {e}")
                stats["error"] += 1

    print(f"\n{river_name} Summary:")
    print(f"  Total rasters: {stats['total']}")
    print(f"  Successfully downloaded: {stats['success']}")
    print(f"  Already existed: {stats['skipped']}")
    print(f"  No detection layers: {stats['no_layers']}")
    print(f"  No features: {stats['no_features']}")
    print(f"  Errors: {stats['error']}")
    print(f"\nResults saved to: {out_dir}/")

    return stats


def main():
    if "PICTERRA_API_KEY" not in os.environ:
        raise RuntimeError("PICTERRA_API_KEY is not set")

    RESULTS_BASE.mkdir(exist_ok=True)

    all_stats = []

    for river in RIVERS:
        river_stats = download_river(river, max_workers=10)
        all_stats.append(river_stats)

    # Print overall summary
    print(f"\n{'='*70}")
    print(f"OVERALL SUMMARY")
    print(f"{'='*70}")

    for stats in all_stats:
        print(f"{stats['river']:12s}: {stats['success']:4d} downloaded, "
              f"{stats['skipped']:4d} skipped, {stats['error']:2d} errors "
              f"(total: {stats['total']})")

    total_downloaded = sum(s['success'] for s in all_stats)
    total_rasters = sum(s['total'] for s in all_stats)

    print(f"\nTotal: {total_downloaded} new files downloaded from {total_rasters} rasters")
    print(f"{'='*70}")


if __name__ == "__main__":
    main()
