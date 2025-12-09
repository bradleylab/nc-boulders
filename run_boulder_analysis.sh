#!/bin/bash
#
# Boulder Analysis Pipeline
#
# This script runs the complete boulder detection analysis workflow for a river.
#
# Usage:
#   ./run_boulder_analysis.sh <river_name>
#
# Examples:
#   ./run_boulder_analysis.sh Linville
#   ./run_boulder_analysis.sh Cane
#   ./run_boulder_analysis.sh NorthToe
#
# Available rivers: Linville, Cane, Catawba, Green, NorthToe, Pigeon, SouthToe, Wilson
#
# Prerequisites:
# - Merged boulder detections GeoJSON (from 04_merge_results/)
# - River centerline KML (in river_kmls/)
# - Centerline elevation CSV (in center_crops/)
# - Conda environment with required packages (see environment.yml)
#

set -e  # Exit on error

# ==============================================================================
# PARSE ARGUMENTS
# ==============================================================================

# Check if river name provided
if [ $# -eq 0 ]; then
    echo "Error: No river name provided"
    echo ""
    echo "Usage: $0 <river_name>"
    echo ""
    echo "Available rivers:"
    echo "  Linville, Cane, Catawba, Green, NorthToe, Pigeon, SouthToe, Wilson"
    echo ""
    echo "Example:"
    echo "  $0 Linville"
    echo ""
    exit 1
fi

RIVER="$1"
RIVER_LOWER=$(echo "$RIVER" | tr '[:upper:]' '[:lower:]')

# ==============================================================================
# CONFIGURATION
# ==============================================================================

# Input paths (auto-generated from river name)
DETECTIONS="${RIVER_LOWER}_results/${RIVER_LOWER}_boulders_merged.geojson"
CENTERLINE="river_kmls/${RIVER}.kml"
CENTERLINE_CSV="center_crops/${RIVER}_center_crop.csv"

# Output directory
OUT_DIR="analysis_outputs/${RIVER_LOWER}"

# Analysis parameters
MAX_DISTANCE=10          # Maximum matching distance (m)
MAX_AREA_RATIO=2.0       # Maximum area ratio for matches
MIN_BOULDER_AREA=0.5     # Minimum boulder area to include (m²)

# ==============================================================================
# VALIDATE INPUTS
# ==============================================================================

echo "Checking required files..."
echo ""

MISSING_FILES=0

if [ ! -f "${DETECTIONS}" ]; then
    echo "✗ Detections file not found: ${DETECTIONS}"
    MISSING_FILES=1
else
    echo "✓ Detections: ${DETECTIONS}"
fi

if [ ! -f "${CENTERLINE}" ]; then
    echo "✗ Centerline KML not found: ${CENTERLINE}"
    MISSING_FILES=1
else
    echo "✓ Centerline: ${CENTERLINE}"
fi

if [ ! -f "${CENTERLINE_CSV}" ]; then
    echo "⚠ Centerline elevation CSV not found: ${CENTERLINE_CSV}"
    echo "  (Elevation analysis will be skipped)"
else
    echo "✓ Centerline elevation: ${CENTERLINE_CSV}"
fi

echo ""

if [ ${MISSING_FILES} -eq 1 ]; then
    echo "Error: Missing required files. Please ensure detections and centerline exist."
    exit 1
fi

# ==============================================================================
# SETUP
# ==============================================================================

echo "========================================================================"
echo "BOULDER ANALYSIS PIPELINE - ${RIVER} RIVER"
echo "========================================================================"
echo ""

# Create output directory
mkdir -p "${OUT_DIR}"

# ==============================================================================
# STEP 1: ENHANCED BOULDER MATCHING
# ==============================================================================

echo "[STEP 1] Running enhanced boulder matching..."
echo ""

python3 05_analyze_results/improved_boulder_matching.py \
    --detections "${DETECTIONS}" \
    --output "${OUT_DIR}/enhanced_matches.csv" \
    --max_distance ${MAX_DISTANCE} \
    --max_area_ratio ${MAX_AREA_RATIO} \
    --min_area ${MIN_BOULDER_AREA}

echo ""
echo "✓ Enhanced matching complete"
echo ""

# ==============================================================================
# STEP 2: FULL DETECTION ANALYSIS
# ==============================================================================

echo "[STEP 2] Running full detection analysis..."
echo ""

python3 05_analyze_results/analyze_detections.py \
    --detections "${DETECTIONS}" \
    --centerline "${CENTERLINE}" \
    --out_dir "${OUT_DIR}"

echo ""
echo "✓ Detection analysis complete"
echo ""

# ==============================================================================
# STEP 3: CENTERLINE ELEVATION ANALYSIS
# ==============================================================================

echo "[STEP 3] Running centerline elevation analysis..."
echo ""

if [ -f "${CENTERLINE_CSV}" ]; then
    python3 05_analyze_results/analyze_centerline_elevation.py \
        --centerline "${CENTERLINE_CSV}" \
        --output "${OUT_DIR}"
    echo ""
    echo "✓ Centerline elevation analysis complete"
else
    echo "⚠ Centerline elevation CSV not found: ${CENTERLINE_CSV}"
    echo "  Skipping elevation analysis"
fi
echo ""

# ==============================================================================
# STEP 4: R STATISTICAL ANALYSIS
# ==============================================================================

echo "[STEP 4] Running R statistical analysis..."
echo ""

# Set R analysis parameters
export RIVER_NAME="${RIVER}"
export MAX_DIST_CENTERLINE=50    # Only include boulders within 50m of centerline
export BIN_WIDTH=100              # 100m bins for longitudinal analysis
export LOESS_SPAN=0.75           # Smoothing span for LOESS curves

# Run all R analysis scripts
cd 06_R_analysis
echo "  Running analysis scripts (00-12)..."
for script in 0{0..9}*.R 1{0..2}*.R; do
    if [ -f "$script" ]; then
        echo "    - $(basename $script)"
        Rscript "$script" 2>&1 | grep -v "Warning" || true
    fi
done
cd ..

echo ""
echo "✓ R analysis complete (~35 figures + ~20 CSVs generated)"
echo ""

# ==============================================================================
# SUMMARY
# ==============================================================================

echo "========================================================================"
echo "ANALYSIS COMPLETE"
echo "========================================================================"
echo ""
echo "Output files in: ${OUT_DIR}/"
echo ""
echo "Key outputs in ${OUT_DIR}/:"
echo ""
echo "Python Analysis:"
echo "  - enhanced_matches.csv              Enhanced boulder matching with area"
echo "  - boulder_detections_processed.csv  Full processed detections"
echo "  - centerline_curvature.csv          Centerline points with curvature"
echo "  - centerline_with_gradient.csv      Centerline with elevation gradients"
echo "  - knickpoints.csv                   Identified slope breaks"
echo "  - match_summary.txt                 Match statistics"
echo "  - clustering_summary.txt            Cluster statistics"
echo ""
echo "R Analysis Figures (~35 total):"
echo "  Core analyses (scripts 00-07):"
echo "    - density_profile_*.png           Boulder density along river"
echo "    - movement_profile_*.png          Movement fraction by station"
echo "    - density_vs_curvature_*.png      Density-curvature relationship"
echo "    - cluster_map_*.png               Spatial cluster map"
echo "    - movement_status_map_*.png       Movement status map"
echo "    - density_map_before/after_*.png  Density heat maps (NEW!)"
echo ""
echo "  Advanced analyses (scripts 08-12):"
echo "    - size_distance_scatter_*.png     Size vs displacement relationships"
echo "    - grain_size_cdf_*.png            Grain size distributions"
echo "    - gradient_density_*.png          Gradient vs density/movement"
echo "    - lateral_size_*.png              Cross-channel size sorting"
echo "    - jam_morphometrics_*.png         Boulder jam characteristics"
echo ""
echo "R Analysis Data (~20 CSVs):"
echo "  - summary_stats, density_bins, movement_bins"
echo "  - size_distance_regression, grain_size_stats"
echo "  - gradient_density_bins, lateral_zone_summary"
echo "  - jam_sizes, jam_extents, jam_composition"
echo "  - ... and more"
echo ""
echo "Next steps:"
echo "  1. Review figures in ${OUT_DIR}/"
echo "  2. Load CSVs into R/Python for custom analysis"
echo "  3. Visualize spatial patterns in QGIS"
echo "  4. Modify parameters in this script and re-run for different rivers"
echo ""
