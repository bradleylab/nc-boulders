#!/usr/bin/env python3
"""
Master pipeline script for boulder detection analysis.

Provides an interactive menu to run analysis steps for selected rivers.
Automatically skips steps that are already completed.

Pipeline steps:
1. Download detections (if not done)
2. Merge GeoJSONs (if not done)
3. Python preprocessing (analyze_detections.py)
4. R statistical analysis (all R scripts)
5. Create verification lists

Usage:
    python run_pipeline.py
"""

import os
import sys
import subprocess
from pathlib import Path
from datetime import datetime

# Project paths
PROJECT_ROOT = Path(__file__).parent
RESULTS_DIR = PROJECT_ROOT / "results"
ANALYSIS_DIR = PROJECT_ROOT / "analysis_outputs"
RIVER_KMLS_DIR = PROJECT_ROOT / "river_kmls"
SCRIPTS_05 = PROJECT_ROOT / "05_analyze_results"
SCRIPTS_06 = PROJECT_ROOT / "06_R_analysis"

# All rivers in the project
ALL_RIVERS = ["Linville", "Cane", "Catawba", "Green", "NorthToe", "Pigeon", "SouthToe", "Wilson"]


class RiverStatus:
    """Track completion status for each pipeline step."""

    def __init__(self, river_name):
        self.river = river_name
        self.river_lower = river_name.lower()

    def check_merged_geojson(self):
        """Check if merged GeoJSON exists."""
        merged_file = RESULTS_DIR / self.river_lower / f"{self.river_lower}_boulders_merged.geojson"
        return merged_file.exists()

    def check_preprocessed(self):
        """Check if Python preprocessing is done."""
        csv_file = ANALYSIS_DIR / self.river_lower / "tables" / "boulder_detections_processed.csv"
        return csv_file.exists()

    def check_r_analysis(self):
        """Check if R analysis is done (check for key output files)."""
        figures_dir = ANALYSIS_DIR / self.river_lower / "figures"
        if not figures_dir.exists():
            return False
        # Check for a key figure that's created late in the pipeline
        key_files = [
            "longitudinal_profile.png",
            "boulder_density_map.png"
        ]
        return any((figures_dir / f).exists() for f in key_files)

    def check_centerline(self):
        """Check if centerline KML exists."""
        kml_file = RIVER_KMLS_DIR / f"{self.river}.kml"
        # Also check for _centerline suffix
        kml_file_alt = RIVER_KMLS_DIR / f"{self.river}_centerline.kml"
        return kml_file.exists() or kml_file_alt.exists()

    def get_centerline_path(self):
        """Get the actual centerline path."""
        kml_file = RIVER_KMLS_DIR / f"{self.river}.kml"
        kml_file_alt = RIVER_KMLS_DIR / f"{self.river}_centerline.kml"
        if kml_file.exists():
            return kml_file
        elif kml_file_alt.exists():
            return kml_file_alt
        return None

    def count_detection_files(self):
        """Count individual detection GeoJSON files."""
        results_dir = RESULTS_DIR / self.river_lower
        if not results_dir.exists():
            return 0
        return len(list(results_dir.glob(f"{self.river}_*_boulders.geojson")))

    def get_status_summary(self):
        """Get a summary of completion status."""
        return {
            "merged": self.check_merged_geojson(),
            "preprocessed": self.check_preprocessed(),
            "r_analysis": self.check_r_analysis(),
            "centerline": self.check_centerline(),
            "detection_files": self.count_detection_files()
        }


def print_header(text):
    """Print a formatted header."""
    print(f"\n{'='*70}")
    print(f"  {text}")
    print(f"{'='*70}\n")


def print_status_table():
    """Print status table for all rivers."""
    print_header("PIPELINE STATUS")

    print(f"{'River':<12} {'Files':<7} {'Merged':<8} {'Preproc':<9} {'R Analysis':<11} {'Centerline':<11}")
    print("-" * 70)

    for river in ALL_RIVERS:
        status = RiverStatus(river)
        summary = status.get_status_summary()

        files = f"{summary['detection_files']}" if summary['detection_files'] > 0 else "-"
        merged = "✓" if summary['merged'] else "-"
        preproc = "✓" if summary['preprocessed'] else "-"
        r_analysis = "✓" if summary['r_analysis'] else "-"
        centerline = "✓" if summary['centerline'] else "MISSING"

        print(f"{river:<12} {files:<7} {merged:<8} {preproc:<9} {r_analysis:<11} {centerline:<11}")

    print()


def select_rivers():
    """Interactive river selection."""
    print_header("SELECT RIVERS TO PROCESS")

    print("Available rivers:")
    for i, river in enumerate(ALL_RIVERS, 1):
        print(f"  {i}. {river}")

    print("\nOptions:")
    print("  - Enter numbers separated by spaces (e.g., '2 3 5')")
    print("  - Enter 'all' for all rivers")
    print("  - Enter 'new' for rivers without merged GeoJSON")

    choice = input("\nYour choice: ").strip().lower()

    if choice == "all":
        return ALL_RIVERS
    elif choice == "new":
        new_rivers = [r for r in ALL_RIVERS if not RiverStatus(r).check_merged_geojson()]
        print(f"\nSelected {len(new_rivers)} rivers without merged GeoJSON: {', '.join(new_rivers)}")
        return new_rivers
    else:
        try:
            indices = [int(x) - 1 for x in choice.split()]
            selected = [ALL_RIVERS[i] for i in indices if 0 <= i < len(ALL_RIVERS)]
            print(f"\nSelected: {', '.join(selected)}")
            return selected
        except (ValueError, IndexError):
            print("Invalid selection. Please try again.")
            return select_rivers()


def select_steps():
    """Interactive step selection."""
    print_header("SELECT PIPELINE STEPS")

    steps = [
        ("merge", "Merge GeoJSONs"),
        ("preprocess", "Python preprocessing (analyze_detections.py)"),
        ("r_analysis", "R statistical analysis"),
        ("verification", "Create verification lists"),
    ]

    print("Available steps:")
    for i, (key, desc) in enumerate(steps, 1):
        print(f"  {i}. {desc}")

    print("\nOptions:")
    print("  - Enter numbers separated by spaces (e.g., '1 2 3')")
    print("  - Enter 'all' for all steps")

    choice = input("\nYour choice: ").strip().lower()

    if choice == "all":
        return [s[0] for s in steps]
    else:
        try:
            indices = [int(x) - 1 for x in choice.split()]
            selected = [steps[i][0] for i in indices if 0 <= i < len(steps)]
            print(f"\nSelected steps: {', '.join(selected)}")
            return selected
        except (ValueError, IndexError):
            print("Invalid selection. Please try again.")
            return select_steps()


def run_merge(river):
    """Merge individual GeoJSON files into one."""
    print(f"\n--- Merging GeoJSONs for {river} ---")

    status = RiverStatus(river)
    if status.check_merged_geojson():
        print(f"✓ Merged file already exists, skipping")
        return True

    # Run merge script for this specific river
    merge_script = PROJECT_ROOT / "04_merge_results" / "merge_single_river.py"

    # If single river merge script doesn't exist, create it
    if not merge_script.exists():
        print(f"Creating single-river merge script...")
        create_single_river_merge_script()

    cmd = ["python3", str(merge_script), river]
    try:
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        print(result.stdout)
        print(f"✓ Merged GeoJSON created for {river}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"✗ Error merging {river}: {e}")
        print(e.stderr)
        return False


def run_preprocess(river):
    """Run Python preprocessing."""
    print(f"\n--- Preprocessing {river} ---")

    status = RiverStatus(river)

    # Check if centerline exists
    if not status.check_centerline():
        print(f"✗ No centerline KML found for {river}, skipping")
        return False

    # Check if already done
    if status.check_preprocessed():
        print(f"✓ Preprocessing already done, skipping")
        return True

    # Check if merged GeoJSON exists
    if not status.check_merged_geojson():
        print(f"✗ No merged GeoJSON found for {river}, run merge step first")
        return False

    centerline = status.get_centerline_path()
    detections = RESULTS_DIR / status.river_lower / f"{status.river_lower}_boulders_merged.geojson"
    out_dir = ANALYSIS_DIR / status.river_lower

    cmd = [
        "python3",
        str(SCRIPTS_05 / "analyze_detections.py"),
        "--detections", str(detections),
        "--centerline", str(centerline),
        "--out_dir", str(out_dir)
    ]

    try:
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        print(result.stdout)
        print(f"✓ Preprocessing completed for {river}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"✗ Error preprocessing {river}: {e}")
        print(e.stderr)
        return False


def run_r_analysis(river):
    """Run R statistical analysis."""
    print(f"\n--- Running R analysis for {river} ---")

    status = RiverStatus(river)

    # Check if preprocessing is done
    if not status.check_preprocessed():
        print(f"✗ Preprocessing not done for {river}, run preprocess step first")
        return False

    # Check if already done
    if status.check_r_analysis():
        print(f"✓ R analysis already done, skipping")
        return True

    # Get list of R scripts
    r_scripts = sorted(SCRIPTS_06.glob("*.R"))
    r_scripts = [s for s in r_scripts if s.name.startswith(('0', '1'))]  # Only numbered scripts

    os.chdir(SCRIPTS_06)

    env = os.environ.copy()
    env["RIVER_NAME"] = river

    for script in r_scripts:
        print(f"  Running {script.name}...")
        try:
            result = subprocess.run(
                ["Rscript", script.name],
                env=env,
                check=True,
                capture_output=True,
                text=True
            )
            # Print output only if verbose
            if "--verbose" in sys.argv:
                print(result.stdout)
        except subprocess.CalledProcessError as e:
            print(f"  ✗ Error in {script.name}: {e}")
            print(e.stderr)
            os.chdir(PROJECT_ROOT)
            return False

    os.chdir(PROJECT_ROOT)
    print(f"✓ R analysis completed for {river}")
    return True


def run_verification(river):
    """Create verification lists."""
    print(f"\n--- Creating verification list for {river} ---")

    status = RiverStatus(river)

    # Check if preprocessing is done
    if not status.check_preprocessed():
        print(f"✗ Preprocessing not done for {river}, run preprocess step first")
        return False

    # Check if verification list already exists
    verification_file = ANALYSIS_DIR / status.river_lower / "verification" / "verification_list.csv"
    if verification_file.exists():
        print(f"✓ Verification list already exists, skipping")
        return True

    # Check if merged GeoJSON exists
    if not status.check_merged_geojson():
        print(f"✗ No merged GeoJSON found for {river}")
        return False

    geojson = RESULTS_DIR / status.river_lower / f"{status.river_lower}_boulders_merged.geojson"
    csv = ANALYSIS_DIR / status.river_lower / "tables" / "boulder_detections_processed.csv"
    out_dir = ANALYSIS_DIR / status.river_lower / "verification"

    Path(out_dir).mkdir(parents=True, exist_ok=True)

    cmd = [
        "python3",
        str(SCRIPTS_05 / "create_verification_list.py"),
        "--river", river,
        "--processed_csv", str(csv),
        "--geojson", str(geojson),
        "--output", str(out_dir / "verification_list.csv")
    ]

    try:
        result = subprocess.run(cmd, check=True, capture_output=True, text=True)
        print(result.stdout)
        print(f"✓ Verification list created for {river}")
        return True
    except subprocess.CalledProcessError as e:
        print(f"✗ Error creating verification list for {river}: {e}")
        print(e.stderr)
        return False


def create_single_river_merge_script():
    """Create a helper script to merge a single river."""
    script_path = PROJECT_ROOT / "04_merge_results" / "merge_single_river.py"

    content = '''#!/usr/bin/env python3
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
'''

    with open(script_path, "w") as f:
        f.write(content)

    os.chmod(script_path, 0o755)


def main():
    """Main interactive pipeline."""
    print_header("BOULDER DETECTION ANALYSIS PIPELINE")

    # Show current status
    print_status_table()

    # Select rivers
    selected_rivers = select_rivers()
    if not selected_rivers:
        print("No rivers selected. Exiting.")
        return

    # Select steps
    selected_steps = select_steps()
    if not selected_steps:
        print("No steps selected. Exiting.")
        return

    # Confirm
    print_header("PIPELINE EXECUTION PLAN")
    print(f"Rivers: {', '.join(selected_rivers)}")
    print(f"Steps: {', '.join(selected_steps)}")

    confirm = input("\nProceed? (y/n): ").strip().lower()
    if confirm != 'y':
        print("Cancelled.")
        return

    # Execute pipeline
    print_header("EXECUTING PIPELINE")

    results = {}

    for river in selected_rivers:
        print(f"\n{'='*70}")
        print(f"Processing {river.upper()}")
        print(f"{'='*70}")

        river_results = {}

        if "merge" in selected_steps:
            river_results["merge"] = run_merge(river)

        if "preprocess" in selected_steps:
            river_results["preprocess"] = run_preprocess(river)

        if "r_analysis" in selected_steps:
            river_results["r_analysis"] = run_r_analysis(river)

        if "verification" in selected_steps:
            river_results["verification"] = run_verification(river)

        results[river] = river_results

    # Print summary
    print_header("PIPELINE SUMMARY")

    for river, steps in results.items():
        print(f"{river}:")
        for step, success in steps.items():
            status = "✓" if success else "✗"
            print(f"  {status} {step}")
        print()

    print("Pipeline completed!")


if __name__ == "__main__":
    main()
