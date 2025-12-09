#!/usr/bin/env Rscript
#
# Boulder Jam Morphometrics
#
# Research question: What are the characteristics of boulder clusters/jams?
#
# Metrics:
# - Cluster size distribution
# - Spatial extent (length, width, area)
# - Boulder size composition within jams
# - Jam stability (before vs after)
# - Relationship to channel features
#

library(readr)
library(dplyr)
library(ggplot2)
library(scales)
library(sf)

# Load shared data from 00_load_data.R
source("00_load_data.R")

cat("\n=== BOULDER JAM MORPHOMETRICS ===\n\n")

# ==============================================================================
# 1. CLUSTER STATISTICS
# ==============================================================================

cat("[1] Cluster statistics...\n")

# Get clustered boulders only (cluster_id != -1)
clustered <- boulders %>%
  dplyr::filter(cluster_id != -1) %>%
  mutate(cluster_id = as.character(cluster_id))

if (nrow(clustered) == 0) {
  cat("  ✗ No clusters found!\n")
  cat("  Check DBSCAN parameters in analyze_detections.py\n")
  quit(save = "no", status = 0)
}

cat(sprintf("  Total clusters: %d\n", length(unique(clustered$cluster_id))))
cat(sprintf("  Clustered boulders: %d (%.1f%% of total)\n",
            nrow(clustered), 100 * nrow(clustered) / nrow(boulders)))

# Cluster size distribution
cluster_sizes <- clustered %>%
  group_by(time, cluster_id) %>%
  summarise(
    n_boulders = n(),
    .groups = "drop"
  )

cat("\nCluster size distribution:\n")
summary_stats <- cluster_sizes %>%
  group_by(time) %>%
  summarise(
    n_clusters = n(),
    min_size = min(n_boulders),
    q25_size = quantile(n_boulders, 0.25),
    median_size = median(n_boulders),
    q75_size = quantile(n_boulders, 0.75),
    max_size = max(n_boulders),
    mean_size = mean(n_boulders),
    .groups = "drop"
  )
print(summary_stats)
cat("\n")

# ==============================================================================
# 2. SPATIAL EXTENT OF JAMS
# ==============================================================================

cat("[2] Computing jam spatial extents...\n")

jam_extents <- clustered %>%
  group_by(time, cluster_id) %>%
  summarise(
    n_boulders = n(),
    # Bounding box
    x_min = min(x),
    x_max = max(x),
    y_min = min(y),
    y_max = max(y),
    # Extent
    length_x = x_max - x_min,
    length_y = y_max - y_min,
    # Overall length (diagonal of bounding box)
    extent_m = sqrt((x_max - x_min)^2 + (y_max - y_min)^2),
    # Bounding box area
    bbox_area_m2 = (x_max - x_min) * (y_max - y_min),
    # Centroid
    center_x = mean(x),
    center_y = mean(y),
    # Average spacing
    avg_spacing = extent_m / sqrt(n_boulders),
    .groups = "drop"
  )

cat("\nJam spatial extent summary:\n")
extent_summary <- jam_extents %>%
  group_by(time) %>%
  summarise(
    median_extent_m = median(extent_m),
    median_area_m2 = median(bbox_area_m2),
    max_extent_m = max(extent_m),
    max_area_m2 = max(bbox_area_m2),
    .groups = "drop"
  )
print(extent_summary)
cat("\n")

# ==============================================================================
# 3. BOULDER SIZE COMPOSITION WITHIN JAMS
# ==============================================================================

cat("[3] Boulder size composition within jams...\n")

jam_composition <- clustered %>%
  group_by(time, cluster_id) %>%
  summarise(
    n_boulders = n(),
    min_area = min(area_m2, na.rm = TRUE),
    median_area = median(area_m2, na.rm = TRUE),
    mean_area = mean(area_m2, na.rm = TRUE),
    max_area = max(area_m2, na.rm = TRUE),
    sd_area = sd(area_m2, na.rm = TRUE),
    # Coefficient of variation (size heterogeneity)
    cv_area = sd_area / mean_area,
    .groups = "drop"
  ) %>%
  left_join(jam_extents %>% select(time, cluster_id, extent_m, bbox_area_m2),
            by = c("time", "cluster_id"))

cat("\nSize heterogeneity (coefficient of variation):\n")
cv_summary <- jam_composition %>%
  group_by(time) %>%
  summarise(
    median_cv = median(cv_area, na.rm = TRUE),
    .groups = "drop"
  )
print(cv_summary)
cat("\n")

# ==============================================================================
# 4. JAM PERSISTENCE (BEFORE/AFTER OVERLAP)
# ==============================================================================

cat("[4] Analyzing jam persistence...\n")

# Get jam centroids
before_jams <- jam_extents %>%
  dplyr::filter(time == "before") %>%
  select(cluster_id, center_x, center_y, n_boulders, extent_m) %>%
  rename(before_id = cluster_id,
         before_n = n_boulders,
         before_extent = extent_m)

after_jams <- jam_extents %>%
  dplyr::filter(time == "after") %>%
  select(cluster_id, center_x, center_y, n_boulders, extent_m) %>%
  rename(after_id = cluster_id,
         after_n = n_boulders,
         after_extent = extent_m)

# Find nearby jam pairs (within 50m)
if (nrow(before_jams) > 0 & nrow(after_jams) > 0) {
  jam_pairs <- expand.grid(
    before_idx = 1:nrow(before_jams),
    after_idx = 1:nrow(after_jams)
  ) %>%
    mutate(
      dist = sqrt((before_jams$center_x[before_idx] - after_jams$center_x[after_idx])^2 +
                  (before_jams$center_y[before_idx] - after_jams$center_y[after_idx])^2)
    ) %>%
    dplyr::filter(dist < 50) %>%  # Within 50m
    arrange(dist)

  # Greedy matching: each jam matches to closest partner
  matched_before <- c()
  matched_after <- c()
  persistent_jams <- data.frame()

  for (i in 1:nrow(jam_pairs)) {
    b_idx <- jam_pairs$before_idx[i]
    a_idx <- jam_pairs$after_idx[i]

    if (!(b_idx %in% matched_before) & !(a_idx %in% matched_after)) {
      matched_before <- c(matched_before, b_idx)
      matched_after <- c(matched_after, a_idx)

      persistent_jams <- rbind(persistent_jams, data.frame(
        before_id = before_jams$before_id[b_idx],
        after_id = after_jams$after_id[a_idx],
        dist_m = jam_pairs$dist[i],
        before_n = before_jams$before_n[b_idx],
        after_n = after_jams$after_n[a_idx],
        size_change = after_jams$after_n[a_idx] - before_jams$before_n[b_idx]
      ))
    }
  }

  n_persistent <- nrow(persistent_jams)
  n_disappeared <- nrow(before_jams) - n_persistent
  n_appeared <- nrow(after_jams) - n_persistent

  cat(sprintf("  Persistent jams: %d\n", n_persistent))
  cat(sprintf("  Disappeared jams: %d\n", n_disappeared))
  cat(sprintf("  New jams: %d\n\n", n_appeared))

  if (n_persistent > 0) {
    cat("  Mean size change in persistent jams: ")
    cat(sprintf("%.1f boulders\n", mean(persistent_jams$size_change)))
  }
} else {
  cat("  Insufficient jams in both periods for persistence analysis\n")
  persistent_jams <- data.frame()
}

cat("\n")

# ==============================================================================
# 5. JAM LOCATION CHARACTERISTICS
# ==============================================================================

cat("[5] Jam location characteristics...\n")

jam_locations <- jam_extents %>%
  left_join(
    clustered %>%
      group_by(time, cluster_id) %>%
      summarise(
        mean_station = mean(station_m, na.rm = TRUE),
        mean_dist_centerline = mean(dist_to_centerline_m, na.rm = TRUE),
        mean_curvature = mean(curvature, na.rm = TRUE),
        .groups = "drop"
      ),
    by = c("time", "cluster_id")
  )

cat("\nJam locations:\n")
location_summary <- jam_locations %>%
  group_by(time) %>%
  summarise(
    mean_dist_centerline = mean(abs(mean_dist_centerline), na.rm = TRUE),
    mean_curvature = mean(abs(mean_curvature), na.rm = TRUE),
    .groups = "drop"
  )
print(location_summary)
cat("\n")

# ==============================================================================
# 6. FIGURES
# ==============================================================================

cat("[6] Generating figures...\n")

# Figure 1: Cluster size distribution
p1 <- ggplot(cluster_sizes, aes(x = n_boulders, fill = time)) +
  geom_histogram(alpha = 0.6, position = "identity", bins = 20) +
  scale_fill_manual(values = c("before" = "#3182bd", "after" = "#e6550d"),
                    labels = c("Before", "After")) +
  labs(
    title = sprintf("Jam Size Distribution - %s", river_name),
    subtitle = sprintf("Before: %d jams | After: %d jams",
                      sum(cluster_sizes$time == "before"),
                      sum(cluster_sizes$time == "after")),
    x = "Boulders per Jam",
    y = "Number of Jams",
    fill = "Period"
  ) +
  theme_minimal(base_size = 12) +
  theme(
    plot.title = element_text(face = "bold"),
    panel.grid.minor = element_blank()
  )

ggsave(file.path(figures_dir, sprintf("jam_size_distribution_%s.png", tolower(river_name))),
       p1, width = 8, height = 6, dpi = 300)

# Figure 2: Jam spatial extent vs size
p2 <- ggplot(jam_extents, aes(x = n_boulders, y = extent_m, color = time)) +
  geom_point(alpha = 0.6, size = 3) +
  geom_smooth(method = "lm", se = TRUE, linewidth = 1.2) +
  scale_color_manual(values = c("before" = "#3182bd", "after" = "#e6550d"),
                     labels = c("Before", "After")) +
  labs(
    title = sprintf("Jam Size vs Spatial Extent - %s", river_name),
    x = "Number of Boulders",
    y = "Spatial Extent (m)",
    color = "Period"
  ) +
  theme_minimal(base_size = 12) +
  theme(
    plot.title = element_text(face = "bold"),
    legend.position = c(0.15, 0.85),
    panel.grid.minor = element_blank()
  )

ggsave(file.path(figures_dir, sprintf("jam_extent_vs_size_%s.png", tolower(river_name))),
       p2, width = 8, height = 6, dpi = 300)

# Figure 3: Size heterogeneity within jams
p3 <- ggplot(jam_composition, aes(x = n_boulders, y = cv_area, color = time)) +
  geom_point(alpha = 0.6, size = 3) +
  scale_color_manual(values = c("before" = "#3182bd", "after" = "#e6550d"),
                     labels = c("Before", "After")) +
  labs(
    title = sprintf("Jam Size Heterogeneity - %s", river_name),
    subtitle = "Coefficient of variation in boulder area",
    x = "Number of Boulders",
    y = "CV (Boulder Area)",
    color = "Period"
  ) +
  theme_minimal(base_size = 12) +
  theme(
    plot.title = element_text(face = "bold"),
    legend.position = c(0.85, 0.85),
    panel.grid.minor = element_blank()
  )

ggsave(file.path(figures_dir, sprintf("jam_heterogeneity_%s.png", tolower(river_name))),
       p3, width = 8, height = 6, dpi = 300)

# Figure 4: Jam persistence (if applicable)
if (nrow(persistent_jams) > 0) {
  p4 <- ggplot(persistent_jams, aes(x = before_n, y = after_n)) +
    geom_abline(slope = 1, intercept = 0, linetype = "dashed", color = "gray50") +
    geom_point(size = 3, alpha = 0.6, color = "steelblue") +
    labs(
      title = sprintf("Persistent Jam Size Change - %s", river_name),
      subtitle = sprintf("%d jams matched between periods", nrow(persistent_jams)),
      x = "Before (boulders)",
      y = "After (boulders)"
    ) +
    theme_minimal(base_size = 12) +
    theme(
      plot.title = element_text(face = "bold"),
      panel.grid.minor = element_blank()
    )

  ggsave(file.path(figures_dir, sprintf("jam_persistence_%s.png", tolower(river_name))),
         p4, width = 8, height = 6, dpi = 300)

  cat("  ✓ Saved 4 figures\n\n")
} else {
  cat("  ✓ Saved 3 figures\n\n")
}

# ==============================================================================
# 7. EXPORT DATA
# ==============================================================================

cat("[7] Exporting data...\n")

write_csv(cluster_sizes,
          file.path(figures_dir, sprintf("jam_sizes_%s.csv", tolower(river_name))))

write_csv(jam_extents,
          file.path(figures_dir, sprintf("jam_extents_%s.csv", tolower(river_name))))

write_csv(jam_composition,
          file.path(figures_dir, sprintf("jam_composition_%s.csv", tolower(river_name))))

write_csv(jam_locations,
          file.path(figures_dir, sprintf("jam_locations_%s.csv", tolower(river_name))))

if (nrow(persistent_jams) > 0) {
  write_csv(persistent_jams,
            file.path(figures_dir, sprintf("jam_persistence_%s.csv", tolower(river_name))))
  cat("  ✓ Saved 5 CSV files\n\n")
} else {
  cat("  ✓ Saved 4 CSV files\n\n")
}

cat("=== JAM MORPHOMETRICS ANALYSIS COMPLETE ===\n\n")
