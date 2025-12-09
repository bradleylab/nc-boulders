#!/usr/bin/env Rscript
#
# Lateral Size Sorting Analysis
#
# Research question: Do larger boulders preferentially occupy channel center vs margins?
#
# Hypotheses:
# - H1: Larger boulders in channel center (higher flow competence)
# - H2: Smaller boulders on margins (lower energy, deposition)
# - H3: Sorting varies with channel curvature
#
# Methods:
# - Classify boulders by lateral position (center vs margin)
# - Compare size distributions
# - Test for size-distance correlation
#

library(readr)
library(dplyr)
library(ggplot2)
library(scales)

# Load shared data from 00_load_data.R
source("00_load_data.R")

cat("\n=== LATERAL SIZE SORTING ANALYSIS ===\n\n")

# ==============================================================================
# 1. CLASSIFY LATERAL POSITION
# ==============================================================================

cat("[1] Classifying lateral positions...\n")

# Define zones based on distance from centerline
# Assuming channel half-width ~ 15-25m (adjust based on your data)
det_lateral <- boulders %>%
  mutate(
    abs_dist = abs(dist_to_centerline_m),
    lateral_zone = case_when(
      abs_dist < 5 ~ "Center (0-5m)",
      abs_dist < 15 ~ "Mid (5-15m)",
      abs_dist < 30 ~ "Margin (15-30m)",
      TRUE ~ "Floodplain (>30m)"
    ),
    lateral_zone = factor(lateral_zone,
                          levels = c("Center (0-5m)", "Mid (5-15m)",
                                    "Margin (15-30m)", "Floodplain (>30m)"))
  )

zone_summary <- det_lateral %>%
  group_by(time, lateral_zone) %>%
  summarise(
    n = n(),
    mean_area = mean(area_m2, na.rm = TRUE),
    median_area = median(area_m2, na.rm = TRUE),
    sd_area = sd(area_m2, na.rm = TRUE),
    .groups = "drop"
  )

cat("\nBoulders by lateral zone:\n")
print(zone_summary)
cat("\n")

# ==============================================================================
# 2. SIZE DISTRIBUTIONS BY ZONE
# ==============================================================================

cat("[2] Size distributions by lateral zone...\n")

# Statistical test: Kruskal-Wallis (non-parametric ANOVA)
for (t in c("before", "after")) {
  cat(sprintf("  %s period:\n", t))

  data_subset <- det_lateral %>% dplyr::filter(time == t)

  kw_test <- kruskal.test(area_m2 ~ lateral_zone, data = data_subset)

  cat(sprintf("    Kruskal-Wallis H = %.2f, p = %.2e\n",
              kw_test$statistic, kw_test$p.value))

  if (kw_test$p.value < 0.05) {
    cat("    → Significant differences between zones\n")
  } else {
    cat("    → No significant differences between zones\n")
  }
  cat("\n")
}

# ==============================================================================
# 3. SIZE VS DISTANCE (CONTINUOUS)
# ==============================================================================

cat("[3] Continuous size-distance relationship...\n")

# Correlation test
for (t in c("before", "after")) {
  data_subset <- det_lateral %>% dplyr::filter(time == t)

  cor_test <- cor.test(data_subset$abs_dist, data_subset$area_m2,
                       method = "spearman")

  cat(sprintf("  %s: Spearman ρ = %.3f, p = %.2e\n",
              t, cor_test$estimate, cor_test$p.value))
}
cat("\n")

# ==============================================================================
# 4. MOVEMENT PATTERNS BY LATERAL ZONE
# ==============================================================================

cat("[4] Movement patterns by lateral zone...\n")

movement_lateral <- det_lateral %>%
  dplyr::filter(!is.na(status)) %>%
  group_by(lateral_zone) %>%
  summarise(
    n_total = n(),
    n_moved = sum(status == "moved"),
    n_matched = sum(status == "matched"),
    frac_moved = n_moved / n_total,
    mean_disp = mean(disp_m[status == "moved"], na.rm = TRUE),
    .groups = "drop"
  )

cat("Movement by lateral zone:\n")
print(movement_lateral)
cat("\n")

# ==============================================================================
# 5. SIZE SORTING BY CURVATURE
# ==============================================================================

cat("[5] Size sorting by curvature (bends vs straight)...\n")

# Classify reaches by curvature
det_curved <- det_lateral %>%
  mutate(
    abs_curvature = abs(curvature),
    curv_class = case_when(
      abs_curvature < 0.001 ~ "Straight",
      abs_curvature < 0.005 ~ "Low curvature",
      TRUE ~ "High curvature"
    )
  )

# Size by curvature and lateral position
curve_lateral <- det_curved %>%
  group_by(time, curv_class, lateral_zone) %>%
  summarise(
    n = n(),
    median_area = median(area_m2, na.rm = TRUE),
    .groups = "drop"
  ) %>%
  dplyr::filter(n >= 5)  # At least 5 boulders

cat("Sample sizes:\n")
print(curve_lateral %>% select(time, curv_class, lateral_zone, n))
cat("\n")

# ==============================================================================
# 6. FIGURES
# ==============================================================================

cat("[6] Generating figures...\n")

# Figure 1: Boxplot of size by lateral zone
p1 <- ggplot(det_lateral, aes(x = lateral_zone, y = area_m2, fill = time)) +
  geom_boxplot(outlier.alpha = 0.2) +
  scale_y_log10(labels = comma) +
  scale_fill_manual(values = c("before" = "#3182bd", "after" = "#e6550d"),
                    labels = c("Before", "After")) +
  labs(
    title = sprintf("Boulder Size by Lateral Zone - %s", river_name),
    x = "Distance from Centerline",
    y = "Boulder Area (m²)",
    fill = "Period"
  ) +
  theme_minimal(base_size = 12) +
  theme(
    plot.title = element_text(face = "bold"),
    axis.text.x = element_text(angle = 45, hjust = 1),
    panel.grid.major.x = element_blank(),
    panel.grid.minor = element_blank()
  ) +
  annotation_logticks(sides = "l")

ggsave(file.path(figures_dir, sprintf("lateral_size_boxplot_%s.png", tolower(river_name))),
       p1, width = 8, height = 6, dpi = 300)

# Figure 2: Scatter plot - size vs distance
p2 <- ggplot(det_lateral, aes(x = abs_dist, y = area_m2, color = time)) +
  geom_point(alpha = 0.2, size = 1) +
  geom_smooth(method = "loess", linewidth = 1.2, se = TRUE) +
  scale_y_log10(labels = comma) +
  scale_color_manual(values = c("before" = "#3182bd", "after" = "#e6550d"),
                     labels = c("Before", "After")) +
  labs(
    title = sprintf("Size vs Distance from Centerline - %s", river_name),
    subtitle = "LOESS smoothing",
    x = "Distance from Centerline (m)",
    y = "Boulder Area (m²)",
    color = "Period"
  ) +
  theme_minimal(base_size = 12) +
  theme(
    plot.title = element_text(face = "bold"),
    legend.position = c(0.85, 0.85),
    panel.grid.minor = element_blank()
  ) +
  annotation_logticks(sides = "l")

ggsave(file.path(figures_dir, sprintf("lateral_size_scatter_%s.png", tolower(river_name))),
       p2, width = 8, height = 6, dpi = 300)

# Figure 3: Mean size by zone (bar chart)
p3 <- ggplot(zone_summary, aes(x = lateral_zone, y = mean_area, fill = time)) +
  geom_col(position = "dodge", alpha = 0.8) +
  geom_text(aes(label = sprintf("n=%s", comma(n))),
            position = position_dodge(width = 0.9),
            vjust = -0.5, size = 3) +
  scale_fill_manual(values = c("before" = "#3182bd", "after" = "#e6550d"),
                    labels = c("Before", "After")) +
  labs(
    title = sprintf("Mean Boulder Size by Lateral Zone - %s", river_name),
    x = "Distance from Centerline",
    y = "Mean Area (m²)",
    fill = "Period"
  ) +
  theme_minimal(base_size = 12) +
  theme(
    plot.title = element_text(face = "bold"),
    axis.text.x = element_text(angle = 45, hjust = 1),
    panel.grid.major.x = element_blank(),
    panel.grid.minor = element_blank()
  )

ggsave(file.path(figures_dir, sprintf("lateral_size_bars_%s.png", tolower(river_name))),
       p3, width = 8, height = 6, dpi = 300)

# Figure 4: Movement fraction by lateral zone
p4 <- ggplot(movement_lateral, aes(x = lateral_zone, y = frac_moved)) +
  geom_col(fill = "steelblue", alpha = 0.8) +
  geom_text(aes(label = sprintf("n=%d", n_total)),
            vjust = -0.5, size = 3) +
  scale_y_continuous(labels = percent, limits = c(0, NA)) +
  labs(
    title = sprintf("Movement Fraction by Lateral Zone - %s", river_name),
    x = "Distance from Centerline",
    y = "Fraction Moved"
  ) +
  theme_minimal(base_size = 12) +
  theme(
    plot.title = element_text(face = "bold"),
    axis.text.x = element_text(angle = 45, hjust = 1),
    panel.grid.major.x = element_blank(),
    panel.grid.minor = element_blank()
  )

ggsave(file.path(figures_dir, sprintf("lateral_movement_%s.png", tolower(river_name))),
       p4, width = 8, height = 6, dpi = 300)

cat("  ✓ Saved 4 figures\n\n")

# ==============================================================================
# 7. EXPORT DATA
# ==============================================================================

cat("[7] Exporting data...\n")

write_csv(zone_summary,
          file.path(figures_dir, sprintf("lateral_zone_summary_%s.csv", tolower(river_name))))

write_csv(movement_lateral,
          file.path(figures_dir, sprintf("lateral_movement_stats_%s.csv", tolower(river_name))))

cat("  ✓ Saved 2 CSV files\n\n")

cat("=== LATERAL SIZE SORTING ANALYSIS COMPLETE ===\n\n")
