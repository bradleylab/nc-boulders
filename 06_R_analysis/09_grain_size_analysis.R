#!/usr/bin/env Rscript
#
# Grain Size Distribution Analysis
#
# Research question: What is the grain size distribution and does it follow a power law?
#
# Methods:
# - Calculate D16, D50, D84 (16th, 50th, 84th percentiles)
# - Test for power-law distributions
# - Compare before/after distributions
# - Examine spatial variation in grain size
#

library(readr)
library(dplyr)
library(tidyr)
library(ggplot2)
library(scales)

# Load shared data from 00_load_data.R
source("00_load_data.R")

cat("\n=== GRAIN SIZE DISTRIBUTION ANALYSIS ===\n\n")

# ==============================================================================
# 1. OVERALL GRAIN SIZE STATISTICS
# ==============================================================================

cat("[1] Grain size percentiles\n\n")

# Before/after summary
grain_stats <- boulders %>%
  group_by(time) %>%
  summarise(
    n = n(),
    D16 = quantile(area_m2, 0.16, na.rm = TRUE),
    D25 = quantile(area_m2, 0.25, na.rm = TRUE),
    D50 = quantile(area_m2, 0.50, na.rm = TRUE),
    D75 = quantile(area_m2, 0.75, na.rm = TRUE),
    D84 = quantile(area_m2, 0.84, na.rm = TRUE),
    mean_area = mean(area_m2, na.rm = TRUE),
    sd_area = sd(area_m2, na.rm = TRUE),
    .groups = "drop"
  )

print(grain_stats)
cat("\n")

# Sorting coefficient (Folk & Ward measure)
sorting <- grain_stats %>%
  mutate(
    sorting_coeff = (D84 - D16) / (2 * D50),
    sorting_class = case_when(
      sorting_coeff < 0.35 ~ "Very well sorted",
      sorting_coeff < 0.50 ~ "Well sorted",
      sorting_coeff < 0.70 ~ "Moderately sorted",
      sorting_coeff < 1.00 ~ "Poorly sorted",
      TRUE ~ "Very poorly sorted"
    )
  )

cat("Sorting statistics:\n")
print(sorting %>% select(time, sorting_coeff, sorting_class))
cat("\n")

# ==============================================================================
# 2. POWER LAW ANALYSIS
# ==============================================================================

cat("[2] Power law analysis\n\n")

# For each time period, test if size distribution follows power law
# P(X > x) ∝ x^(-α)

for (t in c("before", "after")) {
  cat(sprintf("  %s period:\n", t))

  sizes <- boulders %>% dplyr::filter(time == t) %>% pull(area_m2)

  # Log-binned frequency distribution
  log_bins <- 10^seq(log10(min(sizes)), log10(max(sizes)), length.out = 20)

  freq_data <- data.frame(
    bin_min = log_bins[-length(log_bins)],
    bin_max = log_bins[-1]
  ) %>%
    mutate(
      bin_center = sqrt(bin_min * bin_max),
      count = sapply(1:nrow(.), function(i) {
        sum(sizes >= bin_min[i] & sizes < bin_max[i])
      })
    ) %>%
    dplyr::filter(count > 0) %>%
    mutate(
      frequency = count / sum(count),
      log_size = log10(bin_center),
      log_freq = log10(frequency)
    )

  # Fit power law (linear regression in log-log space)
  if (nrow(freq_data) >= 3) {
    pl_model <- lm(log_freq ~ log_size, data = freq_data)
    alpha_pl <- -coef(pl_model)[2]
    r2_pl <- summary(pl_model)$r.squared

    cat(sprintf("    Power law exponent (α): %.3f\n", alpha_pl))
    cat(sprintf("    R² (log-log fit): %.3f\n", r2_pl))

    if (r2_pl > 0.8) {
      cat("    → Good fit to power law\n")
    } else {
      cat("    → Poor fit to power law\n")
    }
  } else {
    cat("    → Insufficient bins for power law fit\n")
  }

  cat("\n")
}

# ==============================================================================
# 3. SPATIAL VARIATION IN GRAIN SIZE
# ==============================================================================

cat("[3] Spatial variation in grain size\n\n")

# Bin by station (longitudinal variation)
spatial_grains <- boulders %>%
  mutate(station_bin = floor(station_m / bin_width) * bin_width) %>%
  group_by(time, station_bin) %>%
  summarise(
    n = n(),
    D50 = quantile(area_m2, 0.50, na.rm = TRUE),
    D84 = quantile(area_m2, 0.84, na.rm = TRUE),
    mean_area = mean(area_m2, na.rm = TRUE),
    .groups = "drop"
  ) %>%
  dplyr::filter(n >= 5)  # At least 5 boulders per bin

cat(sprintf("  Created %d spatial bins\n", length(unique(spatial_grains$station_bin))))
cat(sprintf("  D50 range: %.2f - %.2f m²\n",
            min(spatial_grains$D50), max(spatial_grains$D50)))
cat("\n")

# ==============================================================================
# 4. BEFORE/AFTER COMPARISON
# ==============================================================================

cat("[4] Before/after grain size change\n\n")

# Statistical test for difference in distributions
before_sizes <- boulders %>% dplyr::filter(time == "before") %>% pull(area_m2)
after_sizes <- boulders %>% dplyr::filter(time == "after") %>% pull(area_m2)

ks_test <- ks.test(before_sizes, after_sizes)
cat("  Kolmogorov-Smirnov test:\n")
cat(sprintf("    D statistic: %.4f\n", ks_test$statistic))
cat(sprintf("    p-value: %.2e\n", ks_test$p.value))

if (ks_test$p.value < 0.05) {
  cat("    → Distributions are SIGNIFICANTLY different\n")
} else {
  cat("    → Distributions are NOT significantly different\n")
}
cat("\n")

# ==============================================================================
# 5. FIGURES
# ==============================================================================

cat("[5] Generating figures...\n")

# Figure 1: Cumulative distribution function
cdf_data <- boulders %>%
  group_by(time) %>%
  arrange(area_m2) %>%
  mutate(
    cumulative_freq = seq_along(area_m2) / n()
  ) %>%
  ungroup()

p1 <- ggplot(cdf_data, aes(x = area_m2, y = cumulative_freq, color = time)) +
  geom_step(linewidth = 1) +
  scale_x_log10(labels = comma) +
  scale_color_manual(values = c("before" = "#3182bd", "after" = "#e6550d"),
                     labels = c("Before", "After")) +
  labs(
    title = sprintf("Cumulative Size Distribution - %s", river_name),
    subtitle = sprintf("KS test p = %.2e", ks_test$p.value),
    x = "Boulder Area (m²)",
    y = "Cumulative Frequency",
    color = "Period"
  ) +
  theme_minimal(base_size = 12) +
  theme(
    plot.title = element_text(face = "bold"),
    legend.position = c(0.85, 0.2),
    panel.grid.minor = element_blank()
  ) +
  annotation_logticks(sides = "b")

ggsave(file.path(figures_dir, sprintf("grain_size_cdf_%s.png", tolower(river_name))),
       p1, width = 8, height = 6, dpi = 300)

# Figure 2: Size distribution histograms
p2 <- ggplot(boulders, aes(x = area_m2, fill = time)) +
  geom_histogram(alpha = 0.6, position = "identity", bins = 50) +
  scale_x_log10(labels = comma) +
  scale_fill_manual(values = c("before" = "#3182bd", "after" = "#e6550d"),
                    labels = c("Before", "After")) +
  facet_wrap(~time, ncol = 1, scales = "free_y") +
  labs(
    title = sprintf("Size Distribution - %s", river_name),
    subtitle = sprintf("Before: n=%s | After: n=%s",
                      comma(sum(boulders$time == "before")),
                      comma(sum(boulders$time == "after"))),
    x = "Boulder Area (m²)",
    y = "Count",
    fill = "Period"
  ) +
  theme_minimal(base_size = 12) +
  theme(
    plot.title = element_text(face = "bold"),
    legend.position = "none",
    panel.grid.minor = element_blank()
  ) +
  annotation_logticks(sides = "b")

ggsave(file.path(figures_dir, sprintf("grain_size_histogram_%s.png", tolower(river_name))),
       p2, width = 8, height = 8, dpi = 300)

# Figure 3: Longitudinal variation in D50
p3 <- ggplot(spatial_grains, aes(x = station_bin, y = D50, color = time)) +
  geom_line(linewidth = 1) +
  geom_point(aes(size = n), alpha = 0.6) +
  scale_color_manual(values = c("before" = "#3182bd", "after" = "#e6550d"),
                     labels = c("Before", "After")) +
  scale_size_continuous(range = c(2, 6)) +
  scale_x_continuous(labels = comma) +
  labs(
    title = sprintf("Longitudinal Variation in Median Size (D50) - %s", river_name),
    subtitle = sprintf("%dm bins | point size = sample size", bin_width),
    x = "Station (m)",
    y = "D50 (m²)",
    color = "Period",
    size = "n"
  ) +
  theme_minimal(base_size = 12) +
  theme(
    plot.title = element_text(face = "bold"),
    legend.position = "right",
    panel.grid.minor = element_blank()
  )

ggsave(file.path(figures_dir, sprintf("grain_size_longitudinal_%s.png", tolower(river_name))),
       p3, width = 10, height = 6, dpi = 300)

cat("  ✓ Saved 3 figures\n\n")

# ==============================================================================
# 6. EXPORT DATA
# ==============================================================================

cat("[6] Exporting data...\n")

# Export grain size statistics
write_csv(grain_stats,
          file.path(figures_dir, sprintf("grain_size_stats_%s.csv", tolower(river_name))))

write_csv(sorting,
          file.path(figures_dir, sprintf("grain_size_sorting_%s.csv", tolower(river_name))))

write_csv(spatial_grains,
          file.path(figures_dir, sprintf("grain_size_spatial_%s.csv", tolower(river_name))))

cat("  ✓ Saved 3 CSV files\n\n")

cat("=== GRAIN SIZE ANALYSIS COMPLETE ===\n\n")
