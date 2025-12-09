# 07_summary_stats.R
# Generate summary statistics table and before/after density cross-plot

library(dplyr)
library(tidyr)
library(ggplot2)
source("00_load_data.R")

# =============================================================================
# 1. SUMMARY TABLE: Boulder counts and movement statistics
# =============================================================================

cat("\n")
cat(strrep("=", 70), "\n")
cat("BOULDER DETECTION SUMMARY STATISTICS\n")
cat(strrep("=", 70), "\n")

# Basic counts by time
count_by_time <- boulders %>%
  group_by(time) %>%
  summarise(
    n_boulders = n(),
    .groups = "drop"
  )

cat("\n--- Boulder Counts by Time Period ---\n")
print(count_by_time)

# Status breakdown
status_summary <- boulders %>%
  group_by(time, status) %>%
  summarise(n = n(), .groups = "drop") %>%
  pivot_wider(names_from = status, values_from = n, values_fill = 0)

cat("\n--- Status Breakdown by Time ---\n")
print(status_summary)

# Movement statistics (for matched/moved boulders)
movement_stats <- boulders %>%
  filter(status %in% c("matched", "moved"), time == "before") %>%
  summarise(
    n_pairs = n(),
    n_matched_stationary = sum(status == "matched"),
    n_moved = sum(status == "moved"),
    pct_moved = round(100 * n_moved / n_pairs, 1),
    disp_mean_m = round(mean(disp_m, na.rm = TRUE), 2),
    disp_median_m = round(median(disp_m, na.rm = TRUE), 2),
    disp_sd_m = round(sd(disp_m, na.rm = TRUE), 2),
    disp_max_m = round(max(disp_m, na.rm = TRUE), 2),
    disp_q25_m = round(quantile(disp_m, 0.25, na.rm = TRUE), 2),
    disp_q75_m = round(quantile(disp_m, 0.75, na.rm = TRUE), 2)
  )

cat("\n--- Movement Statistics (matched boulder pairs) ---\n")
cat("Total matched pairs:", movement_stats$n_pairs, "\n")
cat("  Stationary (disp < 0.5m):", movement_stats$n_matched_stationary, "\n")
cat("  Moved (disp >= 0.5m):", movement_stats$n_moved,
    sprintf("(%.1f%%)\n", movement_stats$pct_moved))
cat("\nDisplacement statistics (moved boulders only):\n")
cat("  Mean:", movement_stats$disp_mean_m, "m\n")
cat("  Median:", movement_stats$disp_median_m, "m\n")
cat("  Std Dev:", movement_stats$disp_sd_m, "m\n")
cat("  IQR:", movement_stats$disp_q25_m, "-", movement_stats$disp_q75_m, "m\n")
cat("  Max:", movement_stats$disp_max_m, "m\n")

# Appeared/disappeared summary
appear_disappear <- boulders %>%
  filter(status %in% c("appeared", "disappeared")) %>%
  group_by(status) %>%
  summarise(n = n(), .groups = "drop")

cat("\n--- Appeared/Disappeared ---\n")
print(appear_disappear)

# Export summary table as CSV
summary_table <- tibble(
  metric = c(
    "Total boulders (before)",
    "Total boulders (after)",
    "Matched pairs",
    "Stationary (disp < 0.5m)",
    "Moved (disp >= 0.5m)",
    "Percent moved",
    "Mean displacement (m)",
    "Median displacement (m)",
    "Max displacement (m)",
    "Appeared (new in after)",
    "Disappeared (missing in after)"
  ),
  value = c(
    sum(boulders$time == "before"),
    sum(boulders$time == "after"),
    movement_stats$n_pairs,
    movement_stats$n_matched_stationary,
    movement_stats$n_moved,
    movement_stats$pct_moved,
    movement_stats$disp_mean_m,
    movement_stats$disp_median_m,
    movement_stats$disp_max_m,
    appear_disappear$n[appear_disappear$status == "appeared"],
    appear_disappear$n[appear_disappear$status == "disappeared"]
  )
)

write_csv(
  summary_table,
  file.path(tables_dir, paste0("summary_stats_", tolower(river_name), ".csv"))
)

cat("\n--- Summary table exported to CSV ---\n")

# =============================================================================
# 2. DISPLACEMENT HISTOGRAM
# =============================================================================

disp_data <- boulders %>%
  filter(status == "moved", time == "before", !is.na(disp_m))

if (nrow(disp_data) > 0) {
  p_disp_hist <- ggplot(disp_data, aes(x = disp_m)) +
    geom_histogram(bins = 30, fill = "steelblue", color = "white", alpha = 0.8) +
    geom_vline(xintercept = median(disp_data$disp_m),
               color = "red", linetype = "dashed", linewidth = 1) +
    annotate("text", x = median(disp_data$disp_m), y = Inf,
             label = sprintf("Median = %.1f m", median(disp_data$disp_m)),
             vjust = 2, hjust = -0.1, color = "red") +
    labs(
      title = paste("Boulder displacement distribution -", river_name),
      subtitle = sprintf("n = %d moved boulders | Mean = %.1f m",
                         nrow(disp_data), mean(disp_data$disp_m)),
      x = "Displacement (m)",
      y = "Count"
    ) +
    theme_bw()

  ggsave(
    filename = file.path(figures_dir, paste0("displacement_hist_", tolower(river_name), ".png")),
    plot = p_disp_hist,
    width = 7, height = 4, dpi = 300
  )
}

# =============================================================================
# 3. BEFORE/AFTER DENSITY CROSS-PLOT
# =============================================================================

cat("\n--- Creating before/after density cross-plot ---\n")

# Compute density by bin for each time period
density_by_bin <- boulders %>%
  mutate(
    bin = floor(station_m / bin_width) * bin_width,
    bin_center = bin + bin_width / 2
  ) %>%
  group_by(time, bin, bin_center) %>%
  summarise(
    n = n(),
    density = n / bin_width,
    .groups = "drop"
  )

# Pivot to get before/after side by side
density_wide <- density_by_bin %>%
  select(time, bin_center, n) %>%
  pivot_wider(names_from = time, values_from = n, values_fill = 0)

# Handle case where column names might vary
if ("before" %in% names(density_wide) && "after" %in% names(density_wide)) {

  # Correlation
  corr <- cor(density_wide$before, density_wide$after)

  # Max value for axis limits
  max_val <- max(c(density_wide$before, density_wide$after)) * 1.1

  p_crossplot <- ggplot(density_wide, aes(x = before, y = after)) +
    geom_abline(slope = 1, intercept = 0, linetype = "dashed", color = "gray50") +
    geom_point(aes(size = before + after), alpha = 0.6, color = "steelblue") +
    geom_smooth(method = "lm", se = TRUE, color = "red", linewidth = 0.8) +
    scale_size_continuous(name = "Total boulders", range = c(1, 6)) +
    coord_fixed(xlim = c(0, max_val), ylim = c(0, max_val)) +
    labs(
      title = paste("Before vs After boulder counts by bin -", river_name),
      subtitle = sprintf("Bin width = %d m | r = %.3f | Dashed line = 1:1",
                         bin_width, corr),
      x = "Boulders per bin (before)",
      y = "Boulders per bin (after)"
    ) +
    theme_bw() +
    theme(legend.position = "right")

  ggsave(
    filename = file.path(figures_dir, paste0("density_crossplot_", tolower(river_name), ".png")),
    plot = p_crossplot,
    width = 7, height = 6, dpi = 300
  )

  # Export cross-plot data
  write_csv(
    density_wide,
    file.path(tables_dir, paste0("density_crossplot_data_", tolower(river_name), ".csv"))
  )

  cat("Correlation (before vs after counts):", round(corr, 3), "\n")

} else {
  cat("Warning: Could not create cross-plot - missing before or after data\n")
}

cat("\n")
cat(strrep("=", 70), "\n")
cat("SUMMARY COMPLETE\n")
cat(strrep("=", 70), "\n")
