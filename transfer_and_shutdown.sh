#!/bin/bash

echo "Starting transfer to Box..."
echo "================================"

# Transfer report
echo "Transferring report..."
rclone copy 01_download_imagery/tile_matching_report.txt "box:NC Boulders/" --progress

# Transfer imagery
echo "Transferring imagery..."
rclone copy river_imagery/ "box:NC Boulders/river_imagery/" --progress

# Verify transfer
echo ""
echo "Verifying transfer..."
rclone size "box:NC Boulders/river_imagery/"

echo ""
echo "✅ Transfer complete!"
echo "Shutting down instance in 60 seconds..."
echo "Press Ctrl+C to cancel shutdown"
sleep 60

# Shutdown
sudo shutdown -h now
