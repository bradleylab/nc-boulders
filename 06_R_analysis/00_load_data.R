# 00_load_data.R

library(readr)
library(dplyr)
library(ggplot2)
library(sf)

# Adjust these paths to wherever you put the outputs from Python
# Set river name via environment variable or default to Linville
river_name <- Sys.getenv("RIVER_NAME", "Linville")
# Configurable bin width for longitudinal analyses (meters)
bin_width <- as.numeric(Sys.getenv("BIN_WIDTH", "100"))
# Maximum distance from centerline to include boulders (meters)
# This filters out false detections and boulders far from the river
max_dist_from_centerline <- as.numeric(Sys.getenv("MAX_DIST_CENTERLINE", "100"))
# Buffer around centerline extent for spatial filtering (meters)
extent_buffer <- as.numeric(Sys.getenv("EXTENT_BUFFER", "200"))
# Path relative to 06_R_analysis/ directory
out_dir <- file.path("..", "analysis_outputs", tolower(river_name))

# Create organized subdirectories
figures_dir <- file.path(out_dir, "figures")
tables_dir <- file.path(out_dir, "tables")
dir.create(figures_dir, showWarnings = FALSE, recursive = TRUE)
dir.create(tables_dir, showWarnings = FALSE, recursive = TRUE)

det_path <- file.path(tables_dir, "boulder_detections_processed.csv")
curv_path <- file.path(tables_dir, "centerline_curvature.csv")

# Check files exist
if (!file.exists(det_path)) {
  stop("Boulder detections file not found: ", det_path)
}
if (!file.exists(curv_path)) {
  stop("Centerline curvature file not found: ", curv_path)
}

boulders_raw <- read_csv(det_path, show_col_types = FALSE)
centerline <- read_csv(curv_path, show_col_types = FALSE)

# Filter to this river and boulders only
boulders_all <- boulders_raw %>%
  dplyr::filter(
    river == river_name,
    class_name == "boulder"
  )

# Define centerline spatial extent (with buffer)
# This ensures we only analyze boulders in the reach with centerline coverage
centerline_extent <- list(
  x_min = min(centerline$x) - extent_buffer,
  x_max = max(centerline$x) + extent_buffer,
  y_min = min(centerline$y) - extent_buffer,
  y_max = max(centerline$y) + extent_buffer
)

cat("\n=== Centerline extent (with", extent_buffer, "m buffer) ===\n")
cat(sprintf("X: %.0f - %.0f\n", centerline_extent$x_min, centerline_extent$x_max))
cat(sprintf("Y: %.0f - %.0f\n\n", centerline_extent$y_min, centerline_extent$y_max))

# Filter by spatial extent first, THEN by distance
n_before_filter <- nrow(boulders_all)

boulders <- boulders_all %>%
  dplyr::filter(
    x >= centerline_extent$x_min,
    x <= centerline_extent$x_max,
    y >= centerline_extent$y_min,
    y <= centerline_extent$y_max,
    dist_to_centerline_m <= max_dist_from_centerline
  )

n_after_filter <- nrow(boulders)
n_removed <- n_before_filter - n_after_filter
pct_removed <- round(100 * n_removed / n_before_filter, 1)

cat("Boulders removed by spatial extent + distance filter:", n_removed,
    sprintf("(%s%%)\n", pct_removed))

# If you want sf objects for mapping
# Replace EPSG code with the one you used in Python
crs_epsg <- 32617

boulders_sf <- st_as_sf(
  boulders,
  coords = c("x", "y"),
  crs = crs_epsg
)

centerline_sf <- centerline %>%
  st_as_sf(coords = c("x", "y"), crs = crs_epsg) %>%
  arrange(station_m)

# Compute match statistics for before-time boulders
before_boulders <- boulders %>% dplyr::filter(time == "before")
n_before <- nrow(before_boulders)
n_matched <- sum(before_boulders$status == "matched")
n_moved <- sum(before_boulders$status == "moved")
n_disappeared <- sum(before_boulders$status == "disappeared")
match_rate <- if(n_before > 0) round(100 * n_matched / n_before, 1) else 0
moved_rate <- if(n_before > 0) round(100 * n_moved / n_before, 1) else 0

# Print summary
cat("\n=== Data loaded for", river_name, "===\n")
cat("Spatial filter: centerline extent ±", extent_buffer, "m buffer\n")
cat("Max distance from centerline:", max_dist_from_centerline, "m\n")
cat("Boulders retained:", nrow(boulders), "/", n_before_filter,
    sprintf("(%s%% removed)\n", pct_removed))
cat("Bin width:", bin_width, "m\n")
cat("\nSpatial extent:\n")
cat("  Station range:", round(min(boulders$station_m)), "-", round(max(boulders$station_m)), "m\n")
cat("  River length:", round(max(centerline$station_m)), "m (", nrow(centerline), "centerline points)\n")
cat("\nTemporal distribution:\n")
cat("  Before:", sum(boulders$time == "before"), "boulders\n")
cat("  After: ", sum(boulders$time == "after"), "boulders\n")
cat("\nMovement statistics (before-time boulders):\n")
cat("  Matched (stable):", n_matched, sprintf("(%s%%)\n", match_rate))
cat("  Moved:          ", n_moved, sprintf("(%s%%)\n", moved_rate))
cat("  Disappeared:    ", n_disappeared, "\n")
cat("\nOutput directory:", out_dir, "\n\n")