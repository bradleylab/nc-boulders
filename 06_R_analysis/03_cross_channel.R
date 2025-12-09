# 03_cross_channel.R

library(dplyr)
library(ggplot2)
source("00_load_data.R")

# Distance to centerline distribution by time
p_hist <- ggplot(
  boulders,
  aes(x = dist_to_centerline_m, fill = time)
) +
  geom_histogram(position = "identity", alpha = 0.4, bins = 40) +
  labs(
    title = paste("Distance to centerline -", river_name),
    x = "Distance to centerline (m)",
    y = "Count"
  ) +
  theme_bw()

ggsave(
  filename = file.path(figures_dir, paste0("dist_to_centerline_hist_", tolower(river_name), ".png")),
  plot = p_hist,
  width = 7, height = 4, dpi = 300
)

# Boxplots by status for before/after combined
p_box <- boulders %>%
  filter(status %in% c("matched", "moved")) %>%  # "matched" = stable between time periods
  ggplot(aes(x = status, y = dist_to_centerline_m)) +
  geom_boxplot(outlier.size = 0.7) +
  labs(
    title = paste("Cross-channel position by movement status -", river_name),
    x = "Status",
    y = "Distance to centerline (m)"
  ) +
  theme_bw()

ggsave(
  filename = file.path(figures_dir, paste0("dist_to_centerline_box_", tolower(river_name), ".png")),
  plot = p_box,
  width = 6, height = 4, dpi = 300
)