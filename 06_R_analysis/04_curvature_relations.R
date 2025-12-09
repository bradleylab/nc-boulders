# 04_curvature_relations.R

library(dplyr)
library(ggplot2)
source("00_load_data.R")

# bin_width inherited from 00_load_data.R
# LOESS smoothing span (0.5-1.0, higher = smoother)
loess_span <- as.numeric(Sys.getenv("LOESS_SPAN", "0.75"))
# Use absolute curvature (bend strength) instead of signed curvature
use_abs_curvature <- Sys.getenv("ABS_CURVATURE", "FALSE") == "TRUE"

# Bin curvature along centerline
curv_bins <- centerline %>%
  mutate(
    bin = floor(station_m / bin_width) * bin_width,
    bin_center = bin + bin_width / 2,
    # Optionally use absolute curvature for bend strength
    curv_for_analysis = if (use_abs_curvature) abs(curvature) else curvature
  ) %>%
  group_by(bin, bin_center) %>%
  summarise(
    mean_curvature = mean(curv_for_analysis, na.rm = TRUE),
    .groups = "drop"
  )

# Density by bin (reusing logic from 01 script)
density_df <- boulders %>%
  mutate(
    bin = floor(station_m / bin_width) * bin_width,
    bin_center = bin + bin_width / 2
  ) %>%
  group_by(time, bin, bin_center) %>%
  summarise(
    n = n(),
    .groups = "drop"
  ) %>%
  mutate(density = n / bin_width)

# Merge curvature with BEFORE density
density_curv <- density_df %>%
  filter(time == "before") %>%
  left_join(curv_bins, by = c("bin", "bin_center"))

write_csv(
  density_curv,
  file.path(tables_dir, paste0("density_curvature_bins_", tolower(river_name), ".csv"))
)

curv_label <- if (use_abs_curvature) "Mean |curvature| (1/m)" else "Mean curvature (1/m)"

p_density_curv <- ggplot(density_curv, aes(x = mean_curvature, y = density)) +
  geom_point(aes(size = n), alpha = 0.6) +
  geom_smooth(method = "loess", se = TRUE, span = loess_span,
              color = "blue", fill = "blue") +
  scale_size_continuous(name = "Sample size", range = c(1, 4)) +
  labs(
    title = paste("Boulder density vs curvature -", river_name),
    subtitle = sprintf("LOESS span = %.2f | Bin width = %d m", loess_span, bin_width),
    x = curv_label,
    y = "Boulder density (count/m)"
  ) +
  theme_bw()

ggsave(
  filename = file.path(figures_dir, paste0("density_vs_curvature_", tolower(river_name), ".png")),
  plot = p_density_curv,
  width = 6, height = 4, dpi = 300
)

# Curvature vs fraction moved
movement_df <- boulders %>%
  filter(
    time == "before",
    status %in% c("matched", "moved")  # "matched" = stable between time periods
  ) %>%
  mutate(
    bin = floor(station_m / bin_width) * bin_width,
    bin_center = bin + bin_width / 2,
    moved_flag = (status == "moved")
  ) %>%
  group_by(bin, bin_center) %>%
  summarise(
    n = n(),
    n_moved = sum(moved_flag),
    frac_moved = if_else(n > 0, n_moved / n, NA_real_),
    .groups = "drop"
  ) %>%
  left_join(curv_bins, by = c("bin", "bin_center"))

write_csv(
  movement_df,
  file.path(tables_dir, paste0("movement_curvature_bins_", tolower(river_name), ".csv"))
)

p_move_curv <- ggplot(movement_df, aes(x = mean_curvature, y = frac_moved)) +
  geom_point(aes(size = n), alpha = 0.6) +
  geom_smooth(method = "loess", se = TRUE, span = loess_span,
              color = "darkgreen", fill = "darkgreen") +
  scale_size_continuous(name = "Sample size", range = c(1, 4)) +
  scale_y_continuous(limits = c(0, 1), labels = scales::percent) +
  labs(
    title = paste("Fraction moved vs curvature -", river_name),
    subtitle = sprintf("LOESS span = %.2f | Bin width = %d m", loess_span, bin_width),
    x = curv_label,
    y = "Fraction moved"
  ) +
  theme_bw()

ggsave(
  filename = file.path(figures_dir, paste0("movement_vs_curvature_", tolower(river_name), ".png")),
  plot = p_move_curv,
  width = 6, height = 4, dpi = 300
)