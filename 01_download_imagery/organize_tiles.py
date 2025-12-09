#!/usr/bin/env python3
"""
Organize river imagery into matched and unmatched pairs.

For each river, creates:
- matched/before/ - tiles that exist in both before AND after
- matched/after/  - tiles that exist in both before AND after
- unmatched/before/ - tiles only in before
- unmatched/after/  - tiles only in after

This helps identify which tiles can be used for before/after comparison.
"""

import os
import shutil
from pathlib import Path

# Configuration
IMAGERY_DIR = Path("../river_imagery")
RIVERS = ["Cane", "CaneHW", "Catawba", "Green", "Linville", 
          "NorthToe", "Pigeon", "SouthToe", "Wilson"]

def get_tile_names(directory):
    """Get set of tile filenames from a directory."""
    if not directory.exists():
        return set()
    return {f.name for f in directory.glob("tile_*.tif")}

def organize_river(river_name, report_file):
    """Organize tiles for one river into matched/unmatched folders."""
    print(f"\n{'='*60}")
    print(f"Processing: {river_name}")
    print(f"{'='*60}")
    
    # Write to report
    report_file.write(f"\n{'='*60}\n")
    report_file.write(f"{river_name}\n")
    report_file.write(f"{'='*60}\n")
    
    river_dir = IMAGERY_DIR / river_name
    before_dir = river_dir / "before"
    after_dir = river_dir / "after"
    
    # Check if directories exist
    if not before_dir.exists() or not after_dir.exists():
        msg = f"⚠️  Skipping {river_name}: before/ or after/ directory missing"
        print(f"  {msg}")
        report_file.write(f"{msg}\n")
        return
    
    # Get tile names
    before_tiles = get_tile_names(before_dir)
    after_tiles = get_tile_names(after_dir)
    
    print(f"  Before tiles: {len(before_tiles)}")
    print(f"  After tiles:  {len(after_tiles)}")
    
    report_file.write(f"Before tiles: {len(before_tiles)}\n")
    report_file.write(f"After tiles:  {len(after_tiles)}\n")
    
    # Find matches and non-matches
    matched = before_tiles & after_tiles  # intersection
    before_only = before_tiles - after_tiles
    after_only = after_tiles - before_tiles
    
    print(f"  Matched pairs: {len(matched)}")
    print(f"  Before only:   {len(before_only)}")
    print(f"  After only:    {len(after_only)}")
    
    report_file.write(f"Matched pairs: {len(matched)}\n")
    report_file.write(f"Before only:   {len(before_only)}\n")
    report_file.write(f"After only:    {len(after_only)}\n")
    
    # List missing tiles
    if before_only:
        report_file.write(f"\nMissing in AFTER (have before, no after):\n")
        for tile in sorted(before_only):
            report_file.write(f"  {tile}\n")
    
    if after_only:
        report_file.write(f"\nMissing in BEFORE (have after, no before):\n")
        for tile in sorted(after_only):
            report_file.write(f"  {tile}\n")
    
    if len(matched) == 0:
        msg = "⚠️  WARNING: No matching tiles found!"
        print(f"  {msg}")
        report_file.write(f"\n{msg}\n")
    
    # Create output directories
    matched_before = river_dir / "matched" / "before"
    matched_after = river_dir / "matched" / "after"
    unmatched_before = river_dir / "unmatched" / "before"
    unmatched_after = river_dir / "unmatched" / "after"
    
    matched_before.mkdir(parents=True, exist_ok=True)
    matched_after.mkdir(parents=True, exist_ok=True)
    
    if before_only:
        unmatched_before.mkdir(parents=True, exist_ok=True)
    if after_only:
        unmatched_after.mkdir(parents=True, exist_ok=True)
    
    # Move matched tiles
    print(f"  Moving matched tiles...")
    for tile in matched:
        shutil.move(str(before_dir / tile), str(matched_before / tile))
        shutil.move(str(after_dir / tile), str(matched_after / tile))
    
    # Move unmatched tiles
    if before_only:
        print(f"  Moving {len(before_only)} unmatched before tiles...")
        for tile in before_only:
            shutil.move(str(before_dir / tile), str(unmatched_before / tile))
    
    if after_only:
        print(f"  Moving {len(after_only)} unmatched after tiles...")
        for tile in after_only:
            shutil.move(str(after_dir / tile), str(unmatched_after / tile))
    
    # Calculate sizes
    matched_size_mb = sum((matched_before / t).stat().st_size for t in matched) / 1024 / 1024
    matched_size_mb += sum((matched_after / t).stat().st_size for t in matched) / 1024 / 1024
    
    # Remove empty original directories
    try:
        if before_dir.exists() and not any(before_dir.iterdir()):
            before_dir.rmdir()
            print(f"  Removed empty before/ directory")
        if after_dir.exists() and not any(after_dir.iterdir()):
            after_dir.rmdir()
            print(f"  Removed empty after/ directory")
    except:
        pass  # Directory not empty or other issue
    
    print(f"  ✅ Complete!")
    print(f"     Matched: {len(matched)} pairs (~{matched_size_mb:.1f} MB)")
    if before_only:
        print(f"     Unmatched before: {len(before_only)} tiles")
    if after_only:
        print(f"     Unmatched after: {len(after_only)} tiles")

def print_summary():
    """Print summary statistics for all rivers."""
    print(f"\n{'='*60}")
    print("SUMMARY")
    print(f"{'='*60}")
    print(f"{'River':<12} {'Matched':>10} {'Before Only':>12} {'After Only':>12}")
    print(f"{'-'*12} {'-'*10} {'-'*12} {'-'*12}")
    
    total_matched = 0
    total_before_only = 0
    total_after_only = 0
    
    for river in RIVERS:
        river_dir = IMAGERY_DIR / river
        
        matched_dir = river_dir / "matched" / "before"
        unmatched_before_dir = river_dir / "unmatched" / "before"
        unmatched_after_dir = river_dir / "unmatched" / "after"
        
        matched = len(list(matched_dir.glob("tile_*.tif"))) if matched_dir.exists() else 0
        before_only = len(list(unmatched_before_dir.glob("tile_*.tif"))) if unmatched_before_dir.exists() else 0
        after_only = len(list(unmatched_after_dir.glob("tile_*.tif"))) if unmatched_after_dir.exists() else 0
        
        if matched > 0 or before_only > 0 or after_only > 0:
            print(f"{river:<12} {matched:>10} {before_only:>12} {after_only:>12}")
            total_matched += matched
            total_before_only += before_only
            total_after_only += after_only
    
    print(f"{'-'*12} {'-'*10} {'-'*12} {'-'*12}")
    print(f"{'TOTAL':<12} {total_matched:>10} {total_before_only:>12} {total_after_only:>12}")
    
    print(f"\n{'='*60}")
    print("OUTPUT STRUCTURE")
    print(f"{'='*60}")
    print("""
For each river, the structure is now:

river_imagery/
├── RiverName/
│   ├── matched/         (USE THIS FOR COMPARISON)
│   │   ├── before/      (tiles with before AND after)
│   │   └── after/       (tiles with before AND after)
│   └── unmatched/       (reference only - can't compare)
│       ├── before/      (tiles only in before)
│       └── after/       (tiles only in after)

Original before/ and after/ directories are REMOVED (tiles moved).

For Picterra analysis:
- Upload matched/before/ and matched/after/ for comparison
- Unmatched tiles can't be used for before/after comparison
    """)

def main():
    """Main entry point."""
    print("River Imagery Tile Matcher")
    print("="*60)
    print("This script organizes tiles into matched pairs and unmatched singles.")
    print("⚠️  WARNING: This MOVES files (not copies) to save disk space!")
    print("Original before/ and after/ directories will be removed.")
    print("="*60)
    
    # Confirm with user
    response = input("\nProceed? (y/n): ")
    if response.lower() != 'y':
        print("Cancelled.")
        return
    
    # Check if imagery directory exists
    if not IMAGERY_DIR.exists():
        print(f"❌ Error: {IMAGERY_DIR} directory not found!")
        print(f"   Make sure you're in the nc_helene_rivers directory.")
        return
    
    # Open report file
    report_path = Path("tile_matching_report.txt")
    with open(report_path, 'w') as report_file:
        report_file.write("TILE MATCHING REPORT\n")
        report_file.write("="*60 + "\n")
        report_file.write(f"Generated: {Path.cwd()}\n")
        report_file.write("="*60 + "\n")
        
        # Process each river
        for river in RIVERS:
            organize_river(river, report_file)
        
        # Write summary to report
        report_file.write(f"\n{'='*60}\n")
        report_file.write("SUMMARY\n")
        report_file.write(f"{'='*60}\n")
        report_file.write(f"{'River':<12} {'Matched':>10} {'Before Only':>12} {'After Only':>12}\n")
        report_file.write(f"{'-'*12} {'-'*10} {'-'*12} {'-'*12}\n")
        
        total_matched = 0
        total_before_only = 0
        total_after_only = 0
        
        for river in RIVERS:
            river_dir = IMAGERY_DIR / river
            
            matched_dir = river_dir / "matched" / "before"
            unmatched_before_dir = river_dir / "unmatched" / "before"
            unmatched_after_dir = river_dir / "unmatched" / "after"
            
            matched = len(list(matched_dir.glob("tile_*.tif"))) if matched_dir.exists() else 0
            before_only = len(list(unmatched_before_dir.glob("tile_*.tif"))) if unmatched_before_dir.exists() else 0
            after_only = len(list(unmatched_after_dir.glob("tile_*.tif"))) if unmatched_after_dir.exists() else 0
            
            if matched > 0 or before_only > 0 or after_only > 0:
                line = f"{river:<12} {matched:>10} {before_only:>12} {after_only:>12}\n"
                report_file.write(line)
                total_matched += matched
                total_before_only += before_only
                total_after_only += after_only
        
        report_file.write(f"{'-'*12} {'-'*10} {'-'*12} {'-'*12}\n")
        report_file.write(f"{'TOTAL':<12} {total_matched:>10} {total_before_only:>12} {total_after_only:>12}\n")
    
    # Process each river
    for river in RIVERS:
        # Already done above
        pass
    
    # Print summary
    print_summary()
    
    print(f"\n📄 Detailed report saved to: tile_matching_report.txt")
    print("\n✅ Done! You can now:")
    print("   1. Review tile_matching_report.txt for detailed match info")
    print("   2. Review the matched/ folders to see usable comparisons")
    print("   3. Transfer to Box (both matched/ and unmatched/)")
    print("   4. Use matched/ folders for Picterra boulder detection")

if __name__ == "__main__":
    main()
