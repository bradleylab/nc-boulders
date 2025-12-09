cd ../river_imagery

for river in Cane CaneHW Catawba Green Linville NorthToe Pigeon SouthToe Wilson; do
  for match in matched unmatched; do
    for time in before after; do
      dir="${river}/${match}/${time}"
      if [ -d "$dir" ]; then
        echo "Processing: $dir"
        cd "$dir"
        for file in tile_*.tif; do
          if [ -f "$file" ]; then
            # Extract indices (e.g., "000_033" from "tile_000_033.tif")
            indices=${file#tile_}
            indices=${indices%.tif}
            newname="${river}_${time}_${indices}.tif"
            mv "$file" "$newname"
            echo "  $file → $newname"
          fi
        done
        cd - > /dev/null
      fi
    done
  done
done
