#!/usr/bin/env Rscript
#
# Gradient-Boulder Relationships
#
# Research question: How does channel gradient relate to boulder density and mobility?
#
# Methods:
# - Load centerline elevation data (already processed with gradients)
# - Merge with boulder density bins
# - Analyze gradient vs density, movement, size
# - Test for threshold gradients
#

library(readr)
library(dplyr)
library(ggplot2)
library(scales)

# Load shared data from 00_load_data.R
source("00_load_data.R")

cat("\n=== GRADIENT-BOULDER RELATIONSHIPS ===\n\n")

# ==============================================================================
# 1. LOAD CENTERLINE GRADIENT DATA
# ==============================================================================

cat("[1] Loading centerline gradient data...\n")

gradient_file <- file.path(tables_dir, "centerline_with_gradient.csv")

if (!file.exists(gradient_file)) {
  cat("  ✗ Gradient data not found: ", gradient_file, "\n")
  cat("  Run analyze_centerline_elevation.py first!\n")
  cat("  Skipping gradient analysis.\n\n")
  quit(save = "no", status = 0)
}

centerline_grad <- read_csv(gradient_file, show_col_types = FALSE)

cat(sprintf("  Loaded %s centerline points\n", comma(nrow(centerline_grad))))
cat(sprintf("  Gradient range: %.4f - %.4f (m/m)\n",
            min(centerline_grad$gradient_abs, na.rm = TRUE),
            max(centerline_grad$gradient_abs, na.rm = TRUE)))
cat("\n")

# ==============================================================================
# 2. COMPUTE BOULDER DENSITY BY GRADIENT BINS
# ==============================================================================

cat("[2] Computing boulder density by gradient bins...\n")

# Assign each boulder to nearest centerline point to get gradient
det_with_grad <- boulders %>%
  mutate(
    # Bin station to match with centerline data
    station_bin = round(station_m)
  ) %>%
  left_join(
    centerline_grad %>%
      mutate(station_bin = round(distance_m)) %>%
      select(station_bin, gradient_abs, elevation),
    by = "station_bin"
  ) %>%
  dplyr::filter(!is.na(gradient_abs))

cat(sprintf("  Matched %s/%s boulders to gradient data\n",
            comma(nrow(det_with_grad)), comma(nrow(boulders))))

# Create gradient bins
gradient_bins <- det_with_grad %>%
  mutate(
    gradient_bin = cut(gradient_abs,
                       breaks = c(0, 0.01, 0.02, 0.05, 0.1, Inf),
                       labels = c("<1%", "1-2%", "2-5%", "5-10%", ">10%"),
                       include.lowest = TRUE)
  ) %>%
  group_by(time, gradient_bin) %>%
  summarise(
    n_boulders = n(),
    mean_area = mean(area_m2, na.rm = TRUE),
    median_area = median(area_m2, na.rm = TRUE),
    .groups = "drop"
  )

cat("\nBoulder counts by gradient class:\n")
print(gradient_bins)
cat("\n")

# ==============================================================================
# 3. MOVEMENT VS GRADIENT
# ==============================================================================

cat("[3] Movement patterns vs gradient...\n")

movement_grad <- det_with_grad %>%
  dplyr::filter(!is.na(status)) %>%
  mutate(
    gradient_bin = cut(gradient_abs,
                       breaks = c(0, 0.01, 0.02, 0.05, 0.1, Inf),
                       labels = c("<1%", "1-2%", "2-5%", "5-10%", ">10%"),
                       include.lowest = TRUE),
    moved_binary = ifelse(status %in% c("moved", "matched"), 1, 0)
  ) %>%
  group_by(gradient_bin) %>%
  summarise(
    n_total = n(),
    n_moved = sum(status == "moved"),
    n_matched = sum(status == "matched"),
    frac_moved = n_moved / n_total,
    mean_disp = mean(disp_m[status == "moved"], na.rm = TRUE),
    .groups = "drop"
  )

cat("Movement by gradient class:\n")
print(movement_grad)
cat("\n")

# ==============================================================================
# 4. CONTINUOUS GRADIENT ANALYSIS
# ==============================================================================

cat("[4] Continuous gradient analysis...\n")

# Bin by gradient (fine bins for smooth curves)
grad_bins_fine <- det_with_grad %>%
  mutate(gradient_bin_fine = round(gradient_abs, 3)) %>%
  group_by(time, gradient_bin_fine) %>%
  summarise(
    n = n(),
    mean_area = mean(area_m2, na.rm = TRUE),
    .groups = "drop"
  ) %>%
  dplyr::filter(n >= 3)  # At least 3 boulders per bin

cat(sprintf("  Created %d fine gradient bins\n", nrow(grad_bins_fine)))
cat("\n")

# ==============================================================================
# 5. FIGURES
# ==============================================================================

cat("[5] Generating figures...\n")

# Figure 1: Boulder density vs gradient (categorical)
p1 <- ggplot(gradient_bins, aes(x = gradient_bin, y = n_boulders, fill = time)) +
  geom_col(position = "dodge", alpha = 0.8) +
  scale_fill_manual(values = c("before" = "#3182bd", "after" = "#e6550d"),
                    labels = c("Before", "After")) +
  labs(
    title = sprintf("Boulder Counts by Gradient Class - %s", river_name),
    x = "Channel Gradient",
    y = "Number of Boulders",
    fill = "Period"
  ) +
  theme_minimal(base_size = 12) +
  theme(
    plot.title = element_text(face = "bold"),
    panel.grid.major.x = element_blank(),
    panel.grid.minor = element_blank()
  )

ggsave(file.path(figures_dir, sprintf("gradient_density_bars_%s.png", tolower(river_name))),
       p1, width = 8, height = 6, dpi = 300)

# Figure 2: Continuous gradient vs density
p2 <- ggplot(grad_bins_fine, aes(x = gradient_bin_fine, y = n, color = time)) +
  geom_point(alpha = 0.5, size = 2) +
  geom_smooth(method = "loess", span = 0.5, linewidth = 1.2, se = TRUE) +
  scale_x_log10(labels = scales::percent) +
  scale_color_manual(values = c("before" = "#3182bd", "after" = "#e6550d"),
                     labels = c("Before", "After")) +
  labs(
    title = sprintf("Boulder Density vs Gradient - %s", river_name),
    subtitle = "LOESS smoothing (span = 0.5)",
    x = "Channel Gradient (log scale)",
    y = "Boulders per Bin",
    color = "Period"
  ) +
  theme_minimal(base_size = 12) +
  theme(
    plot.title = element_text(face = "bold"),
    legend.position = c(0.85, 0.85),
    panel.grid.minor = element_blank()
  ) +
  annotation_logticks(sides = "b")

ggsave(file.path(figures_dir, sprintf("gradient_density_continuous_%s.png", tolower(river_name))),
       p2, width = 8, height = 6, dpi = 300)

# Figure 3: Movement fraction vs gradient
p3 <- ggplot(movement_grad, aes(x = gradient_bin, y = frac_moved)) +
  geom_col(fill = "steelblue", alpha = 0.8) +
  geom_text(aes(label = sprintf("n=%d", n_total)),
            vjust = -0.5, size = 3) +
  scale_y_continuous(labels = percent, limits = c(0, NA)) +
  labs(
    title = sprintf("Movement Fraction by Gradient Class - %s", river_name),
    x = "Channel Gradient",
    y = "Fraction Moved"
  ) +
  theme_minimal(base_size = 12) +
  theme(
    plot.title = element_text(face = "bold"),
    panel.grid.major.x = element_blank(),
    panel.grid.minor = element_blank()
  )

ggsave(file.path(figures_dir, sprintf("gradient_movement_%s.png", tolower(river_name))),
       p3, width = 8, height = 6, dpi = 300)

# Figure 4: Median size vs gradient
p4 <- ggplot(gradient_bins, aes(x = gradient_bin, y = median_area, fill = time)) +
  geom_col(position = "dodge", alpha = 0.8) +
  scale_fill_manual(values = c("before" = "#3182bd", "after" = "#e6550d"),
                    labels = c("Before", "After")) +
  labs(
    title = sprintf("Median Boulder Size by Gradient Class - %s", river_name),
    x = "Channel Gradient",
    y = "Median Area (m²)",
    fill = "Period"
  ) +
  theme_minimal(base_size = 12) +
  theme(
    plot.title = element_text(face = "bold"),
    panel.grid.major.x = element_blank(),
    panel.grid.minor = element_blank()
  )

ggsave(file.path(figures_dir, sprintf("gradient_size_%s.png", tolower(river_name))),
       p4, width = 8, height = 6, dpi = 300)

cat("  ✓ Saved 4 figures\n\n")

# ==============================================================================
# 6. EXPORT DATA
# ==============================================================================

cat("[6] Exporting data...\n")

write_csv(gradient_bins,
          file.path(figures_dir, sprintf("gradient_density_bins_%s.csv", tolower(river_name))))

write_csv(movement_grad,
          file.path(figures_dir, sprintf("gradient_movement_stats_%s.csv", tolower(river_name))))

cat("  ✓ Saved 2 CSV files\n\n")

cat("=== GRADIENT ANALYSIS COMPLETE ===\n\n")
