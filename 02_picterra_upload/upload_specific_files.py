#!/usr/bin/env python3
"""
Boutique upload script for uploading specific files from a list.
Used for re-uploads or uploading a specific subset of files.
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

# Default file list
DEFAULT_FILE_LIST = Path("reupload_list.txt")


def load_file_list(file_list_path):
    """
    Load the list of filenames to upload from a text file.
    Returns a list of filenames.
    """
    if not file_list_path.exists():
        raise FileNotFoundError(f"File list not found: {file_list_path.absolute()}")

    filenames = []
    with open(file_list_path, 'r') as f:
        for line in f:
            filename = line.strip()
            if filename:  # Skip empty lines
                filenames.append(filename)

    return filenames


def find_file_path(filename, imagery_dir):
    """
    Find the full path to a file by searching in the river imagery directory.
    Assumes structure: river_imagery/<RIVER>/matched/<before|after>/<filename>

    Args:
        filename: Name of the file (e.g., "Cane_after_011_023.tif")
        imagery_dir: Base directory for river imagery

    Returns:
        Path object if found, None otherwise
    """
    # Parse filename to extract river and period
    # Format: RIVERNAME_PERIOD_XXX_YYY.tif
    parts = filename.split('_')
    if len(parts) < 4:
        return None

    river_name = parts[0]
    period = parts[1]  # "before" or "after"

    # Construct expected path
    expected_path = imagery_dir / river_name / "matched" / period / filename

    if expected_path.exists():
        return expected_path

    return None


def upload_file_list(client, file_list, folder_id, imagery_dir, dry_run=False):
    """
    Upload files from a list.

    Args:
        client: Picterra API client
        file_list: List of filenames to upload
        folder_id: Picterra folder ID
        imagery_dir: Base directory for river imagery
        dry_run: If True, only show what would be uploaded
    """
    print(f"\n{'='*60}")
    print(f"Processing {len(file_list)} files")
    print(f"{'='*60}")

    # First, find all files and group by river/period
    found_files = []
    not_found = []

    for filename in file_list:
        file_path = find_file_path(filename, imagery_dir)
        if file_path:
            found_files.append((filename, file_path))
        else:
            not_found.append(filename)

    print(f"  Found: {len(found_files)} files")
    print(f"  Not found: {len(not_found)} files")

    if not_found:
        print("\n  ⚠️  Files not found:")
        for filename in not_found:
            print(f"    - {filename}")

    if not found_files:
        print("\n  No files to upload. Exiting.")
        return

    if dry_run:
        print("\n  DRY RUN - Would upload:")
        for filename, file_path in found_files:
            print(f"    {filename}")
            print(f"      Path: {file_path}")
        return

    # Actual upload
    print(f"\n  Uploading {len(found_files)} files...")
    success_count = 0
    timeout_count = 0
    error_count = 0

    for i, (filename, file_path) in enumerate(found_files, 1):
        print(f"    [{i}/{len(found_files)}] {filename}...", end=" ", flush=True)

        try:
            raster_id = client.upload_raster(
                filename=str(file_path.absolute()),
                name=filename,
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

    print(f"\n  📊 Summary:")
    print(f"     Successful: {success_count}")
    print(f"     Timeouts: {timeout_count}")
    print(f"     Errors: {error_count}")
    print(f"     Total attempted: {len(found_files)}")


def main():
    """Main upload workflow."""
    # Parse command-line arguments
    parser = argparse.ArgumentParser(
        description='Upload specific files to Picterra from a file list.'
    )
    parser.add_argument(
        '--file-list',
        type=Path,
        default=DEFAULT_FILE_LIST,
        help=f'Path to text file containing list of files to upload (default: {DEFAULT_FILE_LIST})'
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
    is_interactive = sys.stdin.isatty() and not args.no_prompts and not args.skip_dry_run

    print("Picterra Specific Files Upload")
    print("="*60)
    print(f"Folder ID: {FOLDER_ID}")
    print(f"File list: {args.file_list.absolute()}")
    print(f"Image directory: {IMAGERY_DIR.absolute()}")
    print(f"Mode: {'Interactive' if is_interactive else 'Non-interactive (no prompts)'}")
    print("="*60)

    # Load file list
    print("\nLoading file list...")
    try:
        file_list = load_file_list(args.file_list)
        print(f"✅ Loaded {len(file_list)} filenames from {args.file_list.name}")
    except FileNotFoundError as e:
        print(f"❌ {e}")
        return
    except Exception as e:
        print(f"❌ Failed to load file list: {e}")
        return

    # Initialize Picterra client with extended timeout
    print("\nConnecting to Picterra...")
    try:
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
            upload_file_list(client, file_list, FOLDER_ID, IMAGERY_DIR, dry_run=True)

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
    upload_file_list(client, file_list, FOLDER_ID, IMAGERY_DIR, dry_run=False)

    print("\n" + "="*60)
    print("✅ Upload process complete!")
    print(f"\nView in Picterra: https://app.picterra.ch/projects/{FOLDER_ID}")
    print("\nNote: Files marked with ⏱️  may have uploaded despite timeout.")
    print("      Check the Picterra web interface to verify all uploads.")
    print("="*60)


if __name__ == "__main__":
    main()
