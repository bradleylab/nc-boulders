#!/bin/bash
for river in Cane CaneHW Catawba Green Linville NorthToe Pigeon SouthToe Wilson; do
  for period in before after; do
    echo "Creating mosaic for $river/$period..."
    gdal_merge.py -o ../river_imagery/$river/$period/mosaic.tif \
      ../river_imagery/$river/$period/tile_*.tif

    gdalwarp -cutline ../masks/${river}_buffer.geojson -crop_to_cutline \
      ../river_imagery/$river/$period/mosaic.tif \
      ../river_imagery/$river/$period/mosaic_clipped.tif
  done
done
