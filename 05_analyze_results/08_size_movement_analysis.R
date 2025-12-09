# 08_size_movement_analysis.R
# Analyze relationships between boulder size and movement patterns

library(dplyr)
library(ggplot2)
library(readr)
source("00_load_data.R")

cat("\n")
cat(strrep("=", 70), "\n")
cat("BOULDER SIZE-MOVEMENT ANALYSIS\n")
cat(strrep("=", 70), "\n\n")

# =============================================================================
# 1. LOAD ENHANCED MATCHING RESULTS
# =============================================================================

# If you've run the improved matching script, load those results
# Otherwise, use the existing match_id from the basic matching

# Try to load enhanced matches
enhanced_matches_path <- file.path(out_dir, "enhanced_matches.csv")

if (file.exists(enhanced_matches_path)) {
  cat("Using enhanced matching results from:", enhanced_matches_path, "\n\n")
  matches <- read_csv(enhanced_matches_path, show_col_types = FALSE)
  
  # Merge with boulder data
  boulders_matched <- boulders %>%
    left_join(
      matches %>% 
        filter(status %in% c("matched", "moved")) %>%
        select(before_idx, after_idx, distance_m, before_area, after_area, 
               area_ratio, match_score),
      by = c("before_idx", "after_idx")  # Assumes you've added indices
    )
} else {
  cat("Enhanced matches not found, using existing match_id system\n\n")
  
  # Compute areas from geometry
  boulders$area_m2 <- st_area(boulders_sf) %>% as.numeric()
  
  # Get matched pairs
  boulders_matched <- boulders %>%
    filter(match_id >= 0) %>%
    arrange(match_id, time) %>%
    group_by(match_id) %>%
    mutate(
      n_in_pair = n(),
      before_area = area_m2[time == "before"],
      after_area = area_m2[time == "after"]
    ) %>%
    filter(n_in_pair == 2) %>%
    ungroup()
}

# =============================================================================
# 2. SIZE DISTRIBUTIONS
# =============================================================================

cat("--- Boulder Size Distributions ---\n")

# Summary statistics by time
size_summary <- boulders %>%
  group_by(time) %>%
  summarise(
    n = n(),
    mean_area = mean(area_m2, na.rm = TRUE),
    median_area = median(area_m2, na.rm = TRUE),
    sd_area = sd(area_m2, na.rm = TRUE),
    min_area = min(area_m2, na.rm = TRUE),
    max_area = max(area_m2, na.rm = TRUE),
    q25 = quantile(area_m2, 0.25, na.rm = TRUE),
    q75 = quantile(area_m2, 0.75, na.rm = TRUE),
    .groups = "drop"
  )

print(size_summary)

# Export
write_csv(
  size_summary,
  file.path(out_dir, paste0("size_distribution_summary_", tolower(river_name), ".csv"))
)

# Size distribution histograms
p_size_hist <- ggplot(boulders, aes(x = area_m2, fill = time)) +
  geom_histogram(position = "identity", alpha = 0.5, bins = 50) +
  scale_x_log10(labels = scales::comma) +
  labs(
    title = paste("Boulder area distribution -", river_name),
    subtitle = "Log scale",
    x = "Boulder area (m²)",
    y = "Count",
    fill = "Time"
  ) +
  theme_bw()

ggsave(
  filename = file.path(out_dir, paste0("size_distribution_", tolower(river_name), ".png")),
  plot = p_size_hist,
  width = 7, height = 4, dpi = 300
)

# Cumulative distribution
p_size_cdf <- ggplot(boulders, aes(x = area_m2, color = time)) +
  stat_ecdf(linewidth = 1) +
  scale_x_log10(labels = scales::comma) +
  labs(
    title = paste("Cumulative boulder size distribution -", river_name),
    x = "Boulder area (m²)",
    y = "Cumulative fraction",
    color = "Time"
  ) +
  theme_bw()

ggsave(
  filename = file.path(out_dir, paste0("size_cdf_", tolower(river_name), ".png")),
  plot = p_size_cdf,
  width = 7, height = 4, dpi = 300
)

# =============================================================================
# 3. SIZE-SELECTIVE TRANSPORT ANALYSIS
# =============================================================================

cat("\n--- Size-Selective Transport ---\n")

# Analyze matched pairs only
if (exists("boulders_matched") && nrow(boulders_matched) > 0) {
  
  # Get before-time boulders with match info
  before_with_match <- boulders_matched %>%
    filter(time == "before") %>%
    select(match_id, status, disp_m, area_m2, before_area, after_area, 
           station_m, dist_to_centerline_m, curvature)
  
  # Movement probability by size class
  size_breaks <- c(0, 1, 2, 5, 10, 20, 50, 100, Inf)
  
  before_with_match <- before_with_match %>%
    mutate(
      size_class = cut(
        area_m2, 
        breaks = size_breaks,
        labels = c("<1", "1-2", "2-5", "5-10", "10-20", "20-50", "50-100", ">100"),
        include.lowest = TRUE
      ),
      moved_flag = status == "moved"
    )
  
  size_movement <- before_with_match %>%
    group_by(size_class) %>%
    summarise(
      n = n(),
      n_moved = sum(moved_flag),
      frac_moved = n_moved / n,
      mean_disp = mean(disp_m[moved_flag], na.rm = TRUE),
      median_disp = median(disp_m[moved_flag], na.rm = TRUE),
      .groups = "drop"
    ) %>%
    filter(n >= 5)  # Only show classes with enough data
  
  cat("\nMovement by size class:\n")
  print(size_movement)
  
  write_csv(
    size_movement,
    file.path(out_dir, paste0("size_movement_summary_", tolower(river_name), ".csv"))
  )
  
  # Plot fraction moved by size
  p_size_move <- ggplot(
    size_movement,
    aes(x = size_class, y = frac_moved)
  ) +
    geom_col(fill = "steelblue", alpha = 0.7) +
    geom_text(aes(label = n), vjust = -0.5, size = 3) +
    scale_y_continuous(limits = c(0, 1), labels = scales::percent) +
    labs(
      title = paste("Movement probability by boulder size -", river_name),
      subtitle = "Numbers show sample size per class",
      x = "Boulder area class (m²)",
      y = "Fraction moved"
    ) +
    theme_bw() +
    theme(axis.text.x = element_text(angle = 45, hjust = 1))
  
  ggsave(
    filename = file.path(out_dir, paste0("size_movement_bars_", tolower(river_name), ".png")),
    plot = p_size_move,
    width = 7, height = 5, dpi = 300
  )
  
  # Continuous relationship: size vs displacement
  moved_only <- before_with_match %>%
    filter(moved_flag, !is.na(disp_m))
  
  if (nrow(moved_only) > 10) {
    p_size_disp <- ggplot(moved_only, aes(x = area_m2, y = disp_m)) +
      geom_point(alpha = 0.5, size = 2) +
      geom_smooth(method = "loess", se = TRUE, color = "red") +
      scale_x_log10(labels = scales::comma) +
      labs(
        title = paste("Displacement vs boulder size -", river_name),
        subtitle = sprintf("n = %d moved boulders", nrow(moved_only)),
        x = "Boulder area (m²) - log scale",
        y = "Displacement (m)"
      ) +
      theme_bw()
    
    ggsave(
      filename = file.path(out_dir, paste0("size_displacement_scatter_", 
                                           tolower(river_name), ".png")),
      plot = p_size_disp,
      width = 7, height = 5, dpi = 300
    )
    
    # Test correlation
    cor_test <- cor.test(log10(moved_only$area_m2), moved_only$disp_m)
    cat("\nCorrelation: log10(area) vs displacement\n")
    cat("  r =", round(cor_test$estimate, 3), "\n")
    cat("  p =", signif(cor_test$p.value, 3), "\n")
  }
  
  # ==========================================================================
  # 4. SIZE CHANGE ANALYSIS (for matched boulders)
  # ==========================================================================
  
  cat("\n--- Size Change Analysis ---\n")
  
  # Analyze area changes in matched pairs
  if ("before_area" %in% names(before_with_match) && 
      "after_area" %in% names(before_with_match)) {
    
    size_change <- before_with_match %>%
      filter(!is.na(before_area), !is.na(after_area)) %>%
      mutate(
        area_change_m2 = after_area - before_area,
        area_change_pct = 100 * (after_area - before_area) / before_area,
        area_ratio = after_area / before_area
      )
    
    cat("\nArea change statistics:\n")
    cat("  Mean change:", round(mean(size_change$area_change_pct), 1), "%\n")
    cat("  Median change:", round(median(size_change$area_change_pct), 1), "%\n")
    cat("  SD:", round(sd(size_change$area_change_pct), 1), "%\n")
    cat("  Larger after:", sum(size_change$area_ratio > 1), "\n")
    cat("  Smaller after:", sum(size_change$area_ratio < 1), "\n")
    cat("  Unchanged (±5%):", sum(abs(size_change$area_change_pct) < 5), "\n")
    
    # Plot before vs after area
    p_area_change <- ggplot(size_change, aes(x = before_area, y = after_area)) +
      geom_abline(slope = 1, intercept = 0, linetype = "dashed", color = "gray50") +
      geom_point(aes(color = moved_flag), alpha = 0.6) +
      scale_x_log10(labels = scales::comma) +
      scale_y_log10(labels = scales::comma) +
      scale_color_manual(
        values = c("TRUE" = "red", "FALSE" = "blue"),
        labels = c("TRUE" = "Moved", "FALSE" = "Stationary")
      ) +
      coord_fixed() +
      labs(
        title = paste("Boulder area: before vs after -", river_name),
        subtitle = "Dashed line = no change",
        x = "Before area (m²) - log scale",
        y = "After area (m²) - log scale",
        color = "Status"
      ) +
      theme_bw()
    
    ggsave(
      filename = file.path(out_dir, paste0("area_change_scatter_", 
                                           tolower(river_name), ".png")),
      plot = p_area_change,
      width = 7, height = 6, dpi = 300
    )
  }
  
} else {
  cat("\nNo matched pairs found - skipping size-movement analysis\n")
}

# =============================================================================
# 5. SPATIAL PATTERNS BY SIZE
# =============================================================================

cat("\n--- Spatial Patterns by Size ---\n")

# Bin boulders by size
boulders_binned <- boulders %>%
  mutate(
    size_class = cut(
      area_m2,
      breaks = c(0, 2, 5, 10, 20, Inf),
      labels = c("<2", "2-5", "5-10", "10-20", ">20"),
      include.lowest = TRUE
    ),
    bin = floor(station_m / bin_width) * bin_width,
    bin_center = bin + bin_width / 2
  )

# Count by size class and station
size_spatial <- boulders_binned %>%
  filter(time == "before") %>%  # Just use before for spatial patterns
  group_by(bin_center, size_class) %>%
  summarise(n = n(), .groups = "drop")

p_size_spatial <- ggplot(size_spatial, aes(x = bin_center, y = n, fill = size_class)) +
  geom_col(position = "stack") +
  scale_fill_brewer(palette = "YlOrRd", name = "Area class (m²)") +
  labs(
    title = paste("Longitudinal distribution by size class -", river_name),
    subtitle = sprintf("Before hurricane | Bin width = %d m", bin_width),
    x = "Distance along river (m)",
    y = "Boulder count"
  ) +
  theme_bw()

ggsave(
  filename = file.path(out_dir, paste0("size_spatial_profile_", 
                                       tolower(river_name), ".png")),
  plot = p_size_spatial,
  width = 9, height = 5, dpi = 300
)

cat("\n")
cat(strrep("=", 70), "\n")
cat("SIZE-MOVEMENT ANALYSIS COMPLETE\n")
cat(strrep("=", 70), "\n")
