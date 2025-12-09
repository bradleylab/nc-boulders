# 02_movement_profile.R

library(dplyr)
library(ggplot2)
source("00_load_data.R")

# bin_width inherited from 00_load_data.R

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
  mutate(
    # Binomial confidence intervals (Wilson score)
    se_moved = sqrt(frac_moved * (1 - frac_moved) / n),
    low_sample = n < 10  # flag bins with low sample size
  )

write_csv(
  movement_df,
  file.path(tables_dir, paste0("movement_bins_", tolower(river_name), ".csv"))
)

p_move <- ggplot(movement_df, aes(x = bin_center, y = frac_moved)) +
  geom_ribbon(aes(ymin = pmax(0, frac_moved - se_moved),
                  ymax = pmin(1, frac_moved + se_moved)),
              alpha = 0.2, fill = "steelblue") +
  geom_line(color = "steelblue", linewidth = 0.8) +
  geom_point(aes(size = n, shape = low_sample),
             color = "steelblue", alpha = 0.7) +
  scale_size_continuous(name = "Sample size", range = c(1, 4)) +
  scale_shape_manual(name = "Low sample (n<10)",
                     values = c("FALSE" = 16, "TRUE" = 1),
                     labels = c("FALSE" = "No", "TRUE" = "Yes")) +
  scale_y_continuous(limits = c(0, 1), labels = scales::percent) +
  labs(
    title = paste("Fraction of boulders classified as moved -", river_name),
    subtitle = sprintf("Bin width = %d m | Only matched+moved boulders from 'before' time",
                       bin_width),
    x = "Distance along river (m)",
    y = "Fraction moved"
  ) +
  theme_bw() +
  theme(legend.position = "right")

ggsave(
  filename = file.path(figures_dir, paste0("movement_profile_", tolower(river_name), ".png")),
  plot = p_move,
  width = 8, height = 4, dpi = 300
)