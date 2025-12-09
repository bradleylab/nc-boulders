# 06_planview_movement.R
#
# Spatial maps of boulder patterns

library(dplyr)
library(ggplot2)
library(sf)
library(scales)
source("00_load_data.R")

cat("\n=== SPATIAL MAPS ===\n\n")

# ==============================================================================
# MAP 1: MOVEMENT STATUS
# ==============================================================================

cat("[1] Creating movement status map...\n")

# Focus on before/after movement categories
b_mov <- boulders_sf %>%
  filter(
    status %in% c("matched", "moved", "appeared", "disappeared")  # "matched" = stable
  )

p_status_map <- ggplot() +
  geom_sf(data = centerline_sf, color = "black", linewidth = 0.4) +
  geom_sf(
    data = b_mov,
    aes(color = status),
    size = 0.7,
    alpha = 0.9
  ) +
  coord_sf(datum = st_crs(crs_epsg)) +  # Use UTM projection for axes
  scale_x_continuous(labels = function(x) format(x, big.mark = ",", scientific = FALSE)) +
  scale_y_continuous(labels = function(x) format(x, big.mark = ",", scientific = FALSE)) +
  labs(
    title = paste("Boulder Movement Status -", river_name),
    subtitle = sprintf("Total boulders shown: %s", comma(nrow(b_mov))),
    x = "Easting (m)",
    y = "Northing (m)",
    color = "Status"
  ) +
  scale_color_manual(
    values = c("matched" = "blue", "moved" = "red",
               "appeared" = "green", "disappeared" = "gray50")
  ) +
  theme_bw() +
  theme(
    plot.title = element_text(face = "bold"),
    axis.text.x = element_text(angle = 45, hjust = 1, size = 8),
    axis.text.y = element_text(size = 8)
  )

ggsave(
  filename = file.path(figures_dir, paste0("movement_status_map_", tolower(river_name), ".png")),
  plot = p_status_map,
  width = 10, height = 8, dpi = 300
)

cat("  ✓ Saved movement status map\n\n")

# ==============================================================================
# MAP 2: CENTERLINE DENSITY (COLOR BY BOULDER COUNT PER BIN)
# ==============================================================================

cat("[2] Creating centerline density maps...\n")

# Compute boulder density along centerline (boulders per bin)
det_before <- boulders[boulders$time == "before", ]
det_after <- boulders[boulders$time == "after", ]

density_before <- det_before %>%
  mutate(station_bin = floor(station_m / bin_width) * bin_width) %>%
  group_by(station_bin) %>%
  summarise(
    n_boulders = n(),
    .groups = "drop"
  )

density_after <- det_after %>%
  mutate(station_bin = floor(station_m / bin_width) * bin_width) %>%
  group_by(station_bin) %>%
  summarise(
    n_boulders = n(),
    .groups = "drop"
  )

# Merge with centerline data to get coordinates for each bin
centerline_density_before <- centerline %>%
  mutate(station_bin = floor(station_m / bin_width) * bin_width) %>%
  left_join(density_before, by = "station_bin") %>%
  mutate(n_boulders = ifelse(is.na(n_boulders), 0, n_boulders))

centerline_density_after <- centerline %>%
  mutate(station_bin = floor(station_m / bin_width) * bin_width) %>%
  left_join(density_after, by = "station_bin") %>%
  mutate(n_boulders = ifelse(is.na(n_boulders), 0, n_boulders))

# Before density map
p_density_before <- ggplot() +
  geom_path(
    data = centerline_density_before,
    aes(x = x, y = y, color = n_boulders),
    linewidth = 3,
    alpha = 0.9
  ) +
  coord_equal() +
  scale_x_continuous(labels = function(x) format(x, big.mark = ",", scientific = FALSE)) +
  scale_y_continuous(labels = function(x) format(x, big.mark = ",", scientific = FALSE)) +
  scale_color_viridis_c(option = "plasma", name = sprintf("Boulders\nper %dm", bin_width)) +
  labs(
    title = sprintf("Boulder Density Along Centerline (Before) - %s", river_name),
    subtitle = sprintf("Total: %s boulders | Bin width: %dm", comma(nrow(det_before)), bin_width),
    x = "Easting (m)",
    y = "Northing (m)"
  ) +
  theme_bw() +
  theme(
    plot.title = element_text(face = "bold"),
    axis.text.x = element_text(angle = 45, hjust = 1, size = 8),
    axis.text.y = element_text(size = 8),
    legend.position = "right"
  )

ggsave(
  filename = file.path(figures_dir, paste0("density_map_before_", tolower(river_name), ".png")),
  plot = p_density_before,
  width = 10, height = 8, dpi = 300
)

# After density map
p_density_after <- ggplot() +
  geom_path(
    data = centerline_density_after,
    aes(x = x, y = y, color = n_boulders),
    linewidth = 3,
    alpha = 0.9
  ) +
  coord_equal() +
  scale_x_continuous(labels = function(x) format(x, big.mark = ",", scientific = FALSE)) +
  scale_y_continuous(labels = function(x) format(x, big.mark = ",", scientific = FALSE)) +
  scale_color_viridis_c(option = "plasma", name = sprintf("Boulders\nper %dm", bin_width)) +
  labs(
    title = sprintf("Boulder Density Along Centerline (After) - %s", river_name),
    subtitle = sprintf("Total: %s boulders | Bin width: %dm", comma(nrow(det_after)), bin_width),
    x = "Easting (m)",
    y = "Northing (m)"
  ) +
  theme_bw() +
  theme(
    plot.title = element_text(face = "bold"),
    axis.text.x = element_text(angle = 45, hjust = 1, size = 8),
    axis.text.y = element_text(size = 8),
    legend.position = "right"
  )

ggsave(
  filename = file.path(figures_dir, paste0("density_map_after_", tolower(river_name), ".png")),
  plot = p_density_after,
  width = 10, height = 8, dpi = 300
)

cat("  ✓ Saved centerline density maps (before and after)\n\n")

cat("=== SPATIAL MAPPING COMPLETE ===\n\n")