# 05_clusters.R

library(dplyr)
library(ggplot2)
library(sf)
source("00_load_data.R")

# Compute noise statistics
noise_stats <- boulders %>%
  group_by(time) %>%
  summarise(
    total = n(),
    noise = sum(cluster_id == -1),
    clustered = sum(cluster_id != -1),
    pct_noise = round(100 * noise / total, 1),
    .groups = "drop"
  )

cat("\n=== Cluster statistics ===\n")
print(noise_stats)
cat("\n")

# Summary of cluster sizes (excluding noise = -1)
cluster_summary <- boulders %>%
  filter(cluster_id != -1) %>%
  group_by(time, cluster_id) %>%
  summarise(
    n_boulders = n(),
    .groups = "drop"
  )

write_csv(
  cluster_summary,
  file.path(tables_dir, paste0("cluster_summary_", tolower(river_name), ".csv"))
)

p_cluster_hist <- ggplot(cluster_summary, aes(x = n_boulders)) +
  geom_histogram(bins = 30) +
  facet_wrap(~ time, scales = "free_y") +
  labs(
    title = paste("Cluster size distribution -", river_name),
    x = "Boulders per cluster",
    y = "Number of clusters"
  ) +
  theme_bw()

ggsave(
  filename = file.path(figures_dir, paste0("cluster_size_hist_", tolower(river_name), ".png")),
  plot = p_cluster_hist,
  width = 7, height = 4, dpi = 300
)

# Plan-view map colored by cluster (no legend - too many clusters)
# Use UTM coordinates with equal aspect ratio and readable axis labels
p_cluster_map <- ggplot() +
  geom_sf(data = centerline_sf, color = "black", linewidth = 0.4) +
  geom_sf(
    data = boulders_sf,
    aes(color = as.factor(cluster_id)),
    size = 0.6,
    alpha = 0.7
  ) +
  coord_sf(datum = st_crs(crs_epsg)) +  # Use UTM projection for axes
  scale_x_continuous(labels = function(x) format(x, big.mark = ",", scientific = FALSE)) +
  scale_y_continuous(labels = function(x) format(x, big.mark = ",", scientific = FALSE)) +
  labs(
    title = paste("Boulder clusters -", river_name),
    subtitle = sprintf("Total boulders: %d | Noise rate: %.1f%%",
                       nrow(boulders),
                       noise_stats$pct_noise[1]),
    x = "Easting (m)",
    y = "Northing (m)"
  ) +
  theme_bw() +
  theme(
    legend.position = "none",
    axis.text.x = element_text(angle = 45, hjust = 1, size = 8),
    axis.text.y = element_text(size = 8)
  )

ggsave(
  filename = file.path(figures_dir, paste0("cluster_map_", tolower(river_name), ".png")),
  plot = p_cluster_map,
  width = 10, height = 8, dpi = 300
)