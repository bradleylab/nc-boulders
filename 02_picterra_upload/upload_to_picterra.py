#!/usr/bin/env python3
"""
Upload matched river imagery to Picterra for boulder detection.
"""

import os
import sys
import argparse
from pathlib import Path
from picterra import APIClient

# Configuration
PICTERRA_API_KEY = os.environ.get("PICTERRA_API_KEY")
if not PICTERRA_API_KEY:
    raise ValueError("Please set PICTERRA_API_KEY environment variable")

# Your Picterra folder/project ID
FOLDER_ID = "f0e10172-ced4-48ac-b342-e1fa36f43f51"

# Local directory containing your river imagery
IMAGERY_DIR = Path("../river_imagery")

# Exclusion list CSV file
EXCLUSION_CSV = Path("merged_exclusion_list.csv")

# Rivers to process (excluding Linville, Pigeon, and CaneHW which are already uploaded)
#RIVERS_TO_UPLOAD = ["Cane", "Catawba", "Green", "NorthToe", "SouthToe", "Wilson"]
RIVERS_TO_UPLOAD = ["Pigeon"]

def load_exclusion_list(csv_path):
    """
    Load the list of filenames to exclude from CSV.
    Returns a set of filenames for fast lookup.
    """
    if not csv_path.exists():
        print(f"  ⚠️  Warning: Exclusion list not found at {csv_path.absolute()}")
        return set()

    exclusions = set()
    with open(csv_path, 'r') as f:
        for line in f:
            filename = line.strip()
            if filename:  # Skip empty lines
                exclusions.add(filename)

    return exclusions


def upload_river_tiles(client, river_name, folder_id, dry_run=False):
    """
    Upload matched tiles for one river, skipping files in the exclusion list.
    """
    print(f"\n{'='*60}")
    print(f"Processing: {river_name}")
    print(f"{'='*60}")

    # Load exclusion list
    exclusion_set = load_exclusion_list(EXCLUSION_CSV)
    if exclusion_set:
        print(f"  Loaded {len(exclusion_set)} exclusions from {EXCLUSION_CSV.name}")

    river_dir = IMAGERY_DIR / river_name / "matched"

    if not river_dir.exists():
        print(f"  ⚠️  No matched directory found: {river_dir.absolute()}")
        return

    before_dir = river_dir / "before"
    after_dir = river_dir / "after"

    # Get tile lists
    before_tiles = sorted(before_dir.glob("*.tif")) if before_dir.exists() else []
    after_tiles = sorted(after_dir.glob("*.tif")) if after_dir.exists() else []

    if not before_tiles and not after_tiles:
        print(f"  ⚠️  No .tif files found in {river_dir.absolute()}")
        return

    print(f"  Before tiles: {len(before_tiles)}")
    print(f"  After tiles:  {len(after_tiles)}")
    print(f"  Source dir:   {river_dir.absolute()}")
    
    if dry_run:
        print("\n  DRY RUN - Would upload:")
        skipped_preview = 0
        for tile in before_tiles[:3]:
            if tile.name in exclusion_set:
                print(f"    {tile.name} (would skip - excluded)")
                skipped_preview += 1
            else:
                print(f"    {tile.name}")
        if len(before_tiles) > 3:
            remaining_skipped = sum(1 for t in before_tiles[3:] if t.name in exclusion_set)
            print(f"    ... and {len(before_tiles)-3} more before tiles ({remaining_skipped} excluded)")

        print()
        for tile in after_tiles[:3]:
            if tile.name in exclusion_set:
                print(f"    {tile.name} (would skip - excluded)")
                skipped_preview += 1
            else:
                print(f"    {tile.name}")
        if len(after_tiles) > 3:
            remaining_skipped = sum(1 for t in after_tiles[3:] if t.name in exclusion_set)
            print(f"    ... and {len(after_tiles)-3} more after tiles ({remaining_skipped} excluded)")
        return
    
    # Upload before tiles
    print(f"\n  Uploading {len(before_tiles)} before tiles...")
    success_count = 0
    skipped_count = 0
    timeout_count = 0
    error_count = 0

    for i, tile_path in enumerate(before_tiles, 1):
        raster_name = tile_path.name

        print(f"    [{i}/{len(before_tiles)}] {raster_name}...", end=" ", flush=True)

        # Check if file is in exclusion list
        if raster_name in exclusion_set:
            print("⏭️  Skipped (excluded)")
            skipped_count += 1
            continue

        try:
            raster_id = client.upload_raster(
                filename=str(tile_path.absolute()),
                name=raster_name,
                folder_id=folder_id
            )
            print(f"✅ (ID: {raster_id})")
            success_count += 1
        except Exception as e:
            error_msg = str(e)
            if "timeout" in error_msg.lower() or "timed out" in error_msg.lower():
                print(f"⏱️  Timeout (check Picterra - file may have uploaded)")
                timeout_count += 1
            else:
                print(f"❌ Error: {e}")
                error_count += 1
    
    # Upload after tiles
    print(f"\n  Uploading {len(after_tiles)} after tiles...")

    for i, tile_path in enumerate(after_tiles, 1):
        raster_name = tile_path.name

        print(f"    [{i}/{len(after_tiles)}] {raster_name}...", end=" ", flush=True)

        # Check if file is in exclusion list
        if raster_name in exclusion_set:
            print("⏭️  Skipped (excluded)")
            skipped_count += 1
            continue

        try:
            raster_id = client.upload_raster(
                filename=str(tile_path.absolute()),
                name=raster_name,
                folder_id=folder_id
            )
            print(f"✅ (ID: {raster_id})")
            success_count += 1
        except Exception as e:
            error_msg = str(e)
            if "timeout" in error_msg.lower() or "timed out" in error_msg.lower():
                print(f"⏱️  Timeout (check Picterra - file may have uploaded)")
                timeout_count += 1
            else:
                print(f"❌ Error: {e}")
                error_count += 1
    
    print(f"\n  📊 Summary for {river_name}:")
    print(f"     Successful: {success_count}")
    print(f"     Skipped (excluded): {skipped_count}")
    print(f"     Timeouts: {timeout_count}")
    print(f"     Errors: {error_count}")
    print(f"     Total processed: {len(before_tiles) + len(after_tiles)}")

def main():
    """Main upload workflow."""
    # Parse command-line arguments first
    parser = argparse.ArgumentParser(
        description='Upload matched river imagery to Picterra for boulder detection.'
    )
    parser.add_argument(
        '--no-prompts',
        action='store_true',
        help='Run without interactive prompts (for use with nohup or background jobs)'
    )
    parser.add_argument(
        '--skip-dry-run',
        action='store_true',
        help='Skip dry run and proceed directly to upload (implies --no-prompts)'
    )
    args = parser.parse_args()

    # Determine if running in interactive mode
    # Interactive if: TTY is available AND --no-prompts not set AND --skip-dry-run not set
    is_interactive = sys.stdin.isatty() and not args.no_prompts and not args.skip_dry_run

    print("Picterra Imagery Upload for NC Helene Rivers")
    print("="*60)
    print(f"Folder ID: {FOLDER_ID}")
    print(f"Rivers to upload: {', '.join(RIVERS_TO_UPLOAD)}")
    print(f"Image directory: {IMAGERY_DIR.absolute()}")
    print(f"Mode: {'Interactive' if is_interactive else 'Non-interactive (no prompts)'}")
    print("="*60)

    # Initialize Picterra client with extended timeout
    print("\nConnecting to Picterra...")
    try:
        # Use 10 minute timeout for large file uploads (48MB files)
        client = APIClient(timeout=600)
        print("✅ Connected to Picterra API (timeout: 600s)")
    except Exception as e:
        print(f"❌ Failed to connect: {e}")
        return

    # Handle dry run based on mode
    if is_interactive:
        # Interactive mode - ask user
        response = input("\nRun dry run first? (y/n): ")

        if response.lower() == 'y':
            print("\n" + "="*60)
            print("--- DRY RUN MODE ---")
            print("="*60)
            for river in RIVERS_TO_UPLOAD:
                upload_river_tiles(client, river, FOLDER_ID, dry_run=True)

            print("\n" + "="*60)
            response = input("Proceed with actual upload? (y/n): ")
            if response.lower() != 'y':
                print("Cancelled.")
                return
    else:
        # Non-interactive mode - skip prompts and proceed directly
        print("\n" + "="*60)
        print("Non-interactive mode: Proceeding directly to upload without dry run...")
        print("(Run interactively without --no-prompts or --skip-dry-run for dry run)")
        print("="*60)
    
    # Actual upload
    print("\n" + "="*60)
    print("--- UPLOADING ---")
    print("="*60)
    for river in RIVERS_TO_UPLOAD:
        upload_river_tiles(client, river, FOLDER_ID, dry_run=False)
    
    print("\n" + "="*60)
    print("✅ Upload process complete!")
    print(f"\nView in Picterra: https://app.picterra.ch/projects/{FOLDER_ID}")
    print("\nNote: Files marked with ⏱️  may have uploaded despite timeout.")
    print("      Check the Picterra web interface to verify all uploads.")
    print("="*60)

if __name__ == "__main__":
    main()
