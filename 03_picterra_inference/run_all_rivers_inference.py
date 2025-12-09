#!/usr/bin/env python3
"""
Run boulder detection inference on all rivers EXCEPT Linville.
Then automatically shut down the server.

Rivers to process:
- Cane
- Catawba
- Green
- NorthToe
- Pigeon
- SouthToe
- Wilson

Usage:
    nohup python3 run_all_rivers_inference.py > inference_all_rivers.log 2>&1 &
"""

import os
import subprocess
import time
from datetime import datetime
from picterra import APIClient

# Config
FOLDER_ID = "f0e10172-ced4-48ac-b342-e1fa36f43f51"   # main NC rivers project
DETECTOR_ID = "2f23f345-394c-4174-81bf-675d3b2af1e3"  # boulder detector

# Rivers to process (all except Linville)
RIVERS = ["Cane", "Catawba", "Green", "NorthToe", "Pigeon", "SouthToe", "Wilson"]


def get_river_rasters(client, river_name):
    """
    Get all rasters in FOLDER_ID whose names start with 'river_name_'.
    """
    all_rasters = []
    search_string = f"{river_name}_"

    print(f"\n  Searching for '{search_string}*' rasters...")
    page = client.list_rasters(folder_id=FOLDER_ID, search_string=search_string)

    while page is not None:
        for r in page:
            name = r.get("name", "")
            if name.startswith(search_string):
                all_rasters.append(r)
        page = page.next()

    return all_rasters


def run_inference_on_river(client, river_name):
    """
    Run detector on all rasters for a given river.
    Returns stats dict.
    """
    print(f"\n{'='*70}")
    print(f"Processing {river_name.upper()}")
    print(f"{'='*70}")

    rasters = get_river_rasters(client, river_name)
    print(f"Found {len(rasters)} {river_name} rasters")

    if len(rasters) == 0:
        print(f"  WARNING: No rasters found for {river_name}")
        return {"queued": 0, "errors": 0, "total": 0}

    stats = {"queued": 0, "errors": 0, "total": len(rasters)}

    for i, r in enumerate(rasters, 1):
        rid = r["id"]
        name = r["name"]
        print(f"  [{i}/{len(rasters)}] {name} (id={rid})")

        try:
            op_id = client.run_detector(DETECTOR_ID, rid)
            print(f"    ✓ Queued (operation_id={op_id})")
            stats["queued"] += 1
        except Exception as e:
            print(f"    ✗ Error: {e}")
            stats["errors"] += 1

        # Small delay to avoid rate limiting
        time.sleep(0.5)

    return stats


def shutdown_server():
    """
    Shut down the EC2 instance.
    """
    print(f"\n{'='*70}")
    print(f"SHUTTING DOWN SERVER")
    print(f"{'='*70}")
    print("All inference jobs have been queued.")
    print("Server will shut down in 10 seconds...")
    print("Inference will continue running on Picterra servers.")

    time.sleep(10)

    print("\nExecuting shutdown command...")
    subprocess.run(["sudo", "shutdown", "-h", "now"])


def main():
    start_time = datetime.now()

    print("="*70)
    print("BOULDER DETECTION INFERENCE - ALL RIVERS")
    print("="*70)
    print(f"Start time: {start_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Rivers to process: {', '.join(RIVERS)}")
    print(f"Detector ID: {DETECTOR_ID}")
    print(f"Folder ID: {FOLDER_ID}")
    print("="*70)

    # Check API key
    if "PICTERRA_API_KEY" not in os.environ:
        raise RuntimeError("PICTERRA_API_KEY is not set")

    # Initialize client
    client = APIClient()

    # Process each river
    overall_stats = {
        "total_rasters": 0,
        "total_queued": 0,
        "total_errors": 0,
        "rivers_processed": 0
    }

    river_details = []

    for river in RIVERS:
        try:
            stats = run_inference_on_river(client, river)
            overall_stats["total_rasters"] += stats["total"]
            overall_stats["total_queued"] += stats["queued"]
            overall_stats["total_errors"] += stats["errors"]
            overall_stats["rivers_processed"] += 1

            river_details.append({
                "name": river,
                "rasters": stats["total"],
                "queued": stats["queued"],
                "errors": stats["errors"]
            })

        except Exception as e:
            print(f"\n✗ FATAL ERROR processing {river}: {e}")
            overall_stats["total_errors"] += 1

    # Print summary
    end_time = datetime.now()
    duration = end_time - start_time

    print(f"\n\n{'='*70}")
    print("FINAL SUMMARY")
    print(f"{'='*70}")
    print(f"End time: {end_time.strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"Duration: {duration}")
    print(f"\nRivers processed: {overall_stats['rivers_processed']}/{len(RIVERS)}")
    print(f"Total rasters: {overall_stats['total_rasters']}")
    print(f"Successfully queued: {overall_stats['total_queued']}")
    print(f"Errors: {overall_stats['total_errors']}")

    print(f"\nPer-river breakdown:")
    for r in river_details:
        status = "✓" if r["errors"] == 0 else "✗"
        print(f"  {status} {r['name']:12s}: {r['queued']:3d}/{r['rasters']:3d} rasters queued")

    print(f"\n{'='*70}")

    # Shutdown the server
    if overall_stats["total_queued"] > 0:
        shutdown_server()
    else:
        print("\nWARNING: No jobs were queued. Server will NOT shut down.")
        print("Please check the logs and manually shut down if needed.")


if __name__ == "__main__":
    main()
