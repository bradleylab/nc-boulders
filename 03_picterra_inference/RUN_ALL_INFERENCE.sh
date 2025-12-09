#!/bin/bash
#
# RUN ALL RIVERS INFERENCE
# This script will:
#   1. Run boulder detection on all rivers except Linville
#   2. Automatically shut down the server when done
#
# Usage:
#   ./RUN_ALL_INFERENCE.sh
#
# Or to run in background and disconnect:
#   nohup ./RUN_ALL_INFERENCE.sh > all_rivers_inference.log 2>&1 &
#   tail -f all_rivers_inference.log  # to watch progress
#

set -e  # Exit on error

echo "=========================================="
echo "Boulder Detection Inference - All Rivers"
echo "=========================================="
echo ""

# Check API key
if [ -z "$PICTERRA_API_KEY" ]; then
    echo "ERROR: PICTERRA_API_KEY environment variable is not set"
    echo ""
    echo "Please set it with:"
    echo "  export PICTERRA_API_KEY='your-api-key-here'"
    echo ""
    exit 1
fi

echo "✓ PICTERRA_API_KEY is set"
echo ""

# Change to the script directory
cd "$(dirname "$0")"

# Confirm with user
echo "This script will:"
echo "  1. Run boulder detection on 7 rivers (Cane, Catawba, Green, NorthToe, Pigeon, SouthToe, Wilson)"
echo "  2. Queue all inference jobs to Picterra"
echo "  3. SHUT DOWN THIS SERVER automatically when done"
echo ""
echo "Rivers to process:"
echo "  - Cane"
echo "  - Catawba"
echo "  - Green"
echo "  - NorthToe"
echo "  - Pigeon"
echo "  - SouthToe"
echo "  - Wilson"
echo ""
echo "Inference will continue on Picterra's servers after shutdown."
echo ""

read -p "Continue? (yes/no): " confirm

if [ "$confirm" != "yes" ]; then
    echo "Aborted."
    exit 0
fi

echo ""
echo "Starting inference..."
echo ""

# Run the Python script
python3 run_all_rivers_inference.py

echo ""
echo "Script completed."
