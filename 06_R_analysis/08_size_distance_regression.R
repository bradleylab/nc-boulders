#!/usr/bin/env Rscript
#
# Size-Distance Relationships
#
# Research question: How far do boulders of different sizes move?
# Hypothesis: Larger boulders move shorter distances (power law relationship)
#
# Methods:
# - Linear regression: log(distance) ~ log(area)
# - Quantile regression: examine full distribution (25th, 50th, 75th percentiles)
# - Test for power law: distance ∝ size^(-α)
#

library(readr)
library(dplyr)
library(ggplot2)
library(scales)

# Load shared data from 00_load_data.R
source("00_load_data.R")

cat("\n=== SIZE-DISTANCE RELATIONSHIPS ===\n\n")

# Filter to moved boulders only (status = "moved")
moved <- boulders %>%
  dplyr::filter(status == "moved", disp_m > 0, area_m2 > 0) %>%
  mutate(
    log_area = log10(area_m2),
    log_disp = log10(disp_m),
    size_class = cut(area_m2,
                     breaks = c(0, 1, 5, 10, 20, Inf),
                     labels = c("<1m²", "1-5m²", "5-10m²", "10-20m²", ">20m²"))
  )

cat(sprintf("Moved boulders: %d\n", nrow(moved)))
cat(sprintf("Area range: %.2f - %.2f m²\n", min(moved$area_m2), max(moved$area_m2)))
cat(sprintf("Displacement range: %.2f - %.2f m\n\n", min(moved$disp_m), max(moved$disp_m)))

# ==============================================================================
# 1. LINEAR REGRESSION (log-log)
# ==============================================================================

cat("[1] Linear regression: log(displacement) ~ log(area)\n\n")

lm_model <- lm(log_disp ~ log_area, data = moved)
summary_lm <- summary(lm_model)

cat("  Coefficients:\n")
cat(sprintf("    Intercept: %.3f (SE = %.3f)\n",
            coef(lm_model)[1], summary_lm$coefficients[1,2]))
cat(sprintf("    Slope:     %.3f (SE = %.3f)\n",
            coef(lm_model)[2], summary_lm$coefficients[2,2]))
cat(sprintf("    R²:        %.3f\n", summary_lm$r.squared))
cat(sprintf("    p-value:   %.2e\n\n",
            summary_lm$coefficients[2,4]))

# Interpretation
alpha <- -coef(lm_model)[2]
cat(sprintf("  Power law exponent (α): %.3f\n", alpha))
cat("  Interpretation: distance ∝ size^(%.3f)\n", -alpha)
if (alpha > 0) {
  cat("  → Larger boulders move SHORTER distances\n\n")
} else {
  cat("  → Larger boulders move LONGER distances\n\n")
}

# ==============================================================================
# 2. QUANTILE REGRESSION
# ==============================================================================

cat("[2] Quantile regression (examining full distribution)\n\n")

# Check if quantreg is available, if not use simple quantile summaries
if (requireNamespace("quantreg", quietly = TRUE)) {
  library(quantreg)

  # Fit quantile regressions for 10th, 25th, 50th, 75th, 90th percentiles
  taus <- c(0.1, 0.25, 0.5, 0.75, 0.9)
  qr_models <- lapply(taus, function(tau) {
    quantreg::rq(log_disp ~ log_area, data = moved, tau = tau)
  })

  cat("  Quantile regression slopes:\n")
  for (i in seq_along(taus)) {
    slope <- coef(qr_models[[i]])[2]
    cat(sprintf("    %3dth percentile: %.3f\n", taus[i]*100, slope))
  }
  cat("\n")

  use_quantreg <- TRUE
} else {
  cat("  quantreg package not available, using binned summaries\n\n")
  use_quantreg <- FALSE
}

# ==============================================================================
# 3. SIZE CLASS COMPARISON
# ==============================================================================

cat("[3] Mean displacement by size class\n\n")

size_summary <- moved %>%
  group_by(size_class) %>%
  summarise(
    n = n(),
    mean_disp = mean(disp_m),
    sd_disp = sd(disp_m),
    median_disp = median(disp_m),
    q25_disp = quantile(disp_m, 0.25),
    q75_disp = quantile(disp_m, 0.75),
    .groups = "drop"
  )

print(size_summary)
cat("\n")

# ==============================================================================
# 4. FIGURES
# ==============================================================================

cat("[4] Generating figures...\n")

# Figure 1: Scatter plot with regression line
p1 <- ggplot(moved, aes(x = area_m2, y = disp_m)) +
  geom_point(alpha = 0.3, size = 1.5, color = "steelblue") +
  geom_smooth(method = "lm", color = "red", linewidth = 1) +
  scale_x_log10(labels = comma) +
  scale_y_log10(labels = comma) +
  labs(
    title = sprintf("Size-Distance Relationship - %s", river_name),
    subtitle = sprintf("n = %s moved boulders | slope = %.3f (R² = %.3f)",
                      comma(nrow(moved)), coef(lm_model)[2], summary_lm$r.squared),
    x = "Boulder Area (m²)",
    y = "Displacement (m)"
  ) +
  theme_minimal(base_size = 12) +
  theme(
    plot.title = element_text(face = "bold"),
    panel.grid.minor = element_blank()
  ) +
  annotation_logticks()

ggsave(file.path(figures_dir, sprintf("size_distance_scatter_%s.png", tolower(river_name))),
       p1, width = 8, height = 6, dpi = 300)

# Figure 2: Quantile regression (if available)
if (use_quantreg) {
  # Create prediction data
  pred_data <- data.frame(
    log_area = seq(min(moved$log_area), max(moved$log_area), length.out = 100)
  )
  pred_data$area_m2 <- 10^pred_data$log_area

  # Predict for each quantile
  for (i in seq_along(taus)) {
    pred_col <- paste0("q", taus[i]*100)
    pred_data[[pred_col]] <- 10^predict(qr_models[[i]], newdata = pred_data)
  }

  p2 <- ggplot(moved, aes(x = area_m2, y = disp_m)) +
    geom_point(alpha = 0.2, size = 1, color = "gray50") +
    geom_line(data = pred_data, aes(y = q10), color = "#2166ac", linewidth = 0.8, linetype = "dashed") +
    geom_line(data = pred_data, aes(y = q25), color = "#4393c3", linewidth = 0.8) +
    geom_line(data = pred_data, aes(y = q50), color = "#d6604d", linewidth = 1.2) +
    geom_line(data = pred_data, aes(y = q75), color = "#b2182b", linewidth = 0.8) +
    geom_line(data = pred_data, aes(y = q90), color = "#67001f", linewidth = 0.8, linetype = "dashed") +
    scale_x_log10(labels = comma) +
    scale_y_log10(labels = comma) +
    labs(
      title = sprintf("Quantile Regression - %s", river_name),
      subtitle = "Lines show 10th, 25th, 50th (median), 75th, and 90th percentiles",
      x = "Boulder Area (m²)",
      y = "Displacement (m)"
    ) +
    theme_minimal(base_size = 12) +
    theme(
      plot.title = element_text(face = "bold"),
      panel.grid.minor = element_blank()
    ) +
    annotation_logticks()

  ggsave(file.path(figures_dir, sprintf("size_distance_quantiles_%s.png", tolower(river_name))),
         p2, width = 8, height = 6, dpi = 300)
}

# Figure 3: Boxplot by size class
p3 <- ggplot(moved, aes(x = size_class, y = disp_m, fill = size_class)) +
  geom_boxplot(outlier.alpha = 0.3) +
  scale_y_log10(labels = comma) +
  scale_fill_brewer(palette = "Blues", guide = "none") +
  labs(
    title = sprintf("Displacement by Size Class - %s", river_name),
    subtitle = sprintf("n = %s moved boulders", comma(nrow(moved))),
    x = "Size Class",
    y = "Displacement (m)"
  ) +
  theme_minimal(base_size = 12) +
  theme(
    plot.title = element_text(face = "bold"),
    panel.grid.minor = element_blank(),
    panel.grid.major.x = element_blank()
  ) +
  annotation_logticks(sides = "l")

ggsave(file.path(figures_dir, sprintf("size_distance_boxplot_%s.png", tolower(river_name))),
       p3, width = 8, height = 6, dpi = 300)

cat("  ✓ Saved 3 figures\n\n")

# ==============================================================================
# 5. EXPORT DATA
# ==============================================================================

cat("[5] Exporting data...\n")

# Export regression results
regression_summary <- data.frame(
  river = river_name,
  n_moved = nrow(moved),
  intercept = coef(lm_model)[1],
  slope = coef(lm_model)[2],
  r_squared = summary_lm$r.squared,
  p_value = summary_lm$coefficients[2,4],
  power_law_alpha = alpha
)

write_csv(regression_summary,
          file.path(tables_dir, sprintf("size_distance_regression_%s.csv", tolower(river_name))))

# Export size class summary
write_csv(size_summary,
          file.path(tables_dir, sprintf("size_distance_by_class_%s.csv", tolower(river_name))))

cat("  ✓ Saved 2 CSV files\n\n")

cat("=== SIZE-DISTANCE ANALYSIS COMPLETE ===\n\n")
