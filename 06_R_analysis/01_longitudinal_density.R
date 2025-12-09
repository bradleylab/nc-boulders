# 01_longitudinal_density.R

library(dplyr)
library(ggplot2)
source("00_load_data.R")

# bin_width inherited from 00_load_data.R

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
  mutate(
    density = n / bin_width,   # boulders per meter
    # Poisson confidence intervals for count data
    density_se = sqrt(n) / bin_width
  )

# Save for later modeling if you want
write_csv(
  density_df,
  file.path(tables_dir, paste0("density_bins_", tolower(river_name), ".csv"))
)

# Plot with confidence ribbons
p_density <- ggplot(density_df, aes(x = bin_center, y = density, color = time, fill = time)) +
  geom_ribbon(aes(ymin = pmax(0, density - density_se),
                  ymax = density + density_se),
              alpha = 0.2, color = NA) +
  geom_line(linewidth = 0.8) +
  geom_point(aes(size = n), alpha = 0.7) +
  scale_size_continuous(name = "Sample size", range = c(1, 4)) +
  labs(
    title = paste("Longitudinal boulder density -", river_name),
    subtitle = sprintf("Bin width = %d m | Max dist from centerline = %d m",
                       bin_width, max_dist_from_centerline),
    x = "Distance along river (m)",
    y = "Boulder density (count/m)",
    color = "Time",
    fill = "Time"
  ) +
  theme_bw() +
  theme(legend.position = "right")

ggsave(
  filename = file.path(figures_dir, paste0("density_profile_", tolower(river_name), ".png")),
  plot = p_density,
  width = 8, height = 4, dpi = 300
)