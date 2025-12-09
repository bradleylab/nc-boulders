#!/usr/bin/env python3
"""
Analyze river centerline elevation data from *_center_crop.csv files.

These files appear to contain densely sampled centerline points with elevation,
which can be used for:
1. Computing reach-scale gradients
2. Identifying knickpoints and breaks in slope
3. Relating boulder patterns to local hydraulic conditions
4. Estimating flow depths and velocities

Usage:
    python analyze_centerline_elevation.py \
        --centerline Linville_center_crop.csv \
        --output analysis_outputs/linville/
"""

import argparse
from pathlib import Path

import numpy as np
import pandas as pd
import matplotlib.pyplot as plt
from scipy.signal import savgol_filter

# ==============================================================================
# ANALYSIS FUNCTIONS
# ==============================================================================

def load_centerline(path):
    """
    Load centerline data from CSV.
    
    Expected format (no header):
    id1, id2, x, y, elevation
    """
    df = pd.read_csv(
        path,
        header=None,
        names=['id1', 'id2', 'x', 'y', 'elevation']
    )
    return df


def compute_distance_along(coords):
    """Compute cumulative distance along polyline."""
    diffs = np.diff(coords, axis=0)
    distances = np.sqrt((diffs**2).sum(axis=1))
    return np.concatenate([[0], np.cumsum(distances)])


def compute_gradient(distance, elevation, window=11):
    """
    Compute channel gradient.
    
    Uses Savitzky-Golay filter for smoothing before differentiation.
    
    Args:
        distance: Distance along channel (m)
        elevation: Elevation (m)
        window: Window size for smoothing (odd number)
        
    Returns:
        gradient: Slope (m/m, negative = downstream)
    """
    # Smooth elevation profile
    if len(elevation) < window:
        window = max(5, len(elevation) // 2 * 2 - 1)  # Ensure odd
    
    elev_smooth = savgol_filter(elevation, window_length=window, polyorder=2)
    
    # Compute gradient
    gradient = np.gradient(elev_smooth, distance)
    
    return gradient, elev_smooth


def identify_knickpoints(distance, gradient, percentile=99):
    """
    Identify knickpoints (breaks in slope).

    Args:
        distance: Distance along channel (m)
        gradient: Channel gradient (m/m)
        percentile: Percentile threshold for gradient change (default 99 = top 1%)

    Returns:
        DataFrame of knickpoint locations
    """
    # Compute second derivative of elevation
    grad_change = np.abs(np.gradient(gradient, distance))

    # Use percentile-based threshold
    threshold = np.percentile(grad_change, percentile)

    # Find peaks
    knickpoints = []
    for i in range(1, len(grad_change) - 1):
        if (grad_change[i] > threshold and
            grad_change[i] > grad_change[i-1] and
            grad_change[i] > grad_change[i+1]):
            knickpoints.append({
                'station_m': distance[i],
                'gradient_change': grad_change[i],
                'gradient': gradient[i]
            })

    return pd.DataFrame(knickpoints)


# ==============================================================================
# MAIN PROCESSING
# ==============================================================================

def process_centerline(centerline_path, output_dir):
    """Main processing function."""
    
    print("="*70)
    print("CENTERLINE ELEVATION ANALYSIS")
    print("="*70)
    
    # Create output directory and subdirectories
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    figures_dir = output_dir / "figures"
    tables_dir = output_dir / "tables"
    figures_dir.mkdir(exist_ok=True)
    tables_dir.mkdir(exist_ok=True)
    
    # Load data
    print(f"\n[1] Loading centerline from {centerline_path}...")
    df = load_centerline(centerline_path)
    print(f"  Loaded {len(df)} points")
    print(f"  Coordinate range:")
    print(f"    X: {df.x.min():.1f} - {df.x.max():.1f}")
    print(f"    Y: {df.y.min():.1f} - {df.y.max():.1f}")
    print(f"    Z: {df.elevation.min():.1f} - {df.elevation.max():.1f} m")
    
    # Compute distance along centerline
    print("\n[2] Computing distance along centerline...")
    coords = df[['x', 'y']].values
    df['distance_m'] = compute_distance_along(coords)
    
    total_length = df.distance_m.max()
    print(f"  Total length: {total_length:.1f} m ({total_length/1000:.2f} km)")
    
    # Compute gradient
    print("\n[3] Computing channel gradient...")
    df['gradient'], df['elevation_smooth'] = compute_gradient(
        df.distance_m.values,
        df.elevation.values,
        window=51  # ~500m if points are ~10m apart
    )
    
    # Convert to positive (magnitude)
    df['gradient_abs'] = np.abs(df.gradient)
    
    print(f"  Mean gradient: {df.gradient_abs.mean():.4f} ({100*df.gradient_abs.mean():.2f}%)")
    print(f"  Gradient range: {df.gradient_abs.min():.4f} - {df.gradient_abs.max():.4f}")
    print(f"  Total elevation drop: {df.elevation.max() - df.elevation.min():.1f} m")
    
    # Identify knickpoints
    print("\n[4] Identifying knickpoints...")
    knickpoints_all = identify_knickpoints(
        df.distance_m.values,
        df.gradient.values,
        percentile=99  # Top 1% of gradient changes
    )

    # Further filter to top 10% of identified knickpoints (99.90th percentile overall)
    if len(knickpoints_all) > 0:
        n_keep = max(1, int(len(knickpoints_all) * 0.10))  # Top 10%, minimum 1
        knickpoints = knickpoints_all.nlargest(n_keep, 'gradient_change')
        print(f"  Found {len(knickpoints_all)} potential knickpoints, keeping top {len(knickpoints)} (10%)")
        for _, kp in knickpoints.head(5).iterrows():
            print(f"    Station {kp.station_m:.0f} m: gradient change = {kp.gradient_change:.5f}")
    else:
        knickpoints = knickpoints_all
        print("  No major knickpoints detected")
    
    # Export processed data
    print("\n[5] Exporting data...")
    
    # Main centerline data
    out_file = tables_dir / "centerline_with_gradient.csv"
    df.to_csv(out_file, index=False)
    print(f"  Centerline: {out_file}")

    # Knickpoints
    if len(knickpoints) > 0:
        kp_file = tables_dir / "knickpoints.csv"
        knickpoints.to_csv(kp_file, index=False)
        print(f"  Knickpoints: {kp_file}")
    
    # Create visualizations
    print("\n[6] Creating plots...")
    
    # Figure 1: Longitudinal profile (with boulder density coloring)

    # Try to load boulder data for density coloring
    boulder_density = None
    boulder_file = tables_dir / "boulder_detections_processed.csv"
    if boulder_file.exists():
        try:
            print(f"  Loading boulder data from: {boulder_file}")
            boulders = pd.read_csv(boulder_file)
            # Compute density per bin (using same bin size as gradient plot)
            bin_size = 100  # meters

            # Density for before and after periods
            density_data = []
            for period in ['before', 'after']:
                period_boulders = boulders[boulders['time'] == period].copy()
                period_boulders['bin'] = (period_boulders['station_m'] // bin_size) * bin_size
                counts = period_boulders.groupby('bin').size()

                for bin_start, count in counts.items():
                    density_data.append({
                        'distance_m': bin_start,
                        'period': period,
                        'n_boulders': count
                    })

            if density_data:
                boulder_density = pd.DataFrame(density_data)
                # Pivot to get before/after in columns
                boulder_density_pivot = boulder_density.pivot(index='distance_m', columns='period', values='n_boulders').reset_index()
                boulder_density_pivot.columns.name = None
                boulder_density = boulder_density_pivot
                print(f"  ✓ Boulder density computed for {len(boulder_density)} distance bins")
            else:
                print("  Warning: No boulder density data found")
        except Exception as e:
            print(f"    Note: Could not load boulder data for density coloring: {e}")
    else:
        print(f"  Note: Boulder data file not found at {boulder_file}")

    # Create figure
    fig = plt.figure(figsize=(14, 8))

    if boulder_density is not None:
        # With boulder density: 2 panels
        ax1 = plt.subplot(2, 1, 1)
        ax2 = plt.subplot(2, 1, 2, sharex=ax1)

        # Merge boulder density with centerline data
        df_binned = df.copy()
        df_binned['bin'] = (df_binned['distance_m'] // bin_size) * bin_size
        df_merged = df_binned.merge(boulder_density, left_on='bin', right_on='distance_m', how='left', suffixes=('', '_boulder'))
        df_merged['before'] = df_merged['before'].fillna(0)
        df_merged['after'] = df_merged['after'].fillna(0)

        # Elevation profile colored by boulder density (after period)
        scatter = ax1.scatter(df_merged.distance_m / 1000, df_merged.elevation_smooth,
                            c=df_merged['after'], s=10, alpha=0.8,
                            cmap='plasma', vmin=0)
        cbar1 = plt.colorbar(scatter, ax=ax1)
        cbar1.set_label(f'Boulders per {bin_size}m (After)', fontsize=10)

        # Plot knickpoints along top margin of the panel
        if len(knickpoints) > 0:
            ax1.scatter(knickpoints.station_m / 1000,
                       [1.02] * len(knickpoints),  # Position just above the plot
                       marker='v', s=30, c='red',
                       transform=ax1.get_xaxis_transform(),
                       clip_on=False, zorder=100, label='Knickpoints')

        ax1.set_ylabel('Elevation (m)', fontsize=12)
        ax1.legend(loc='best', fontsize=10)
        ax1.grid(True, alpha=0.3)
        ax1.set_title('Longitudinal Profile (colored by boulder density)', fontsize=14, fontweight='bold')

    else:
        # Without boulder density: 2 panels (original)
        ax1 = plt.subplot(2, 1, 1)
        ax2 = plt.subplot(2, 1, 2, sharex=ax1)

        # Elevation profile (original)
        ax1.plot(df.distance_m / 1000, df.elevation, 'b-', alpha=0.3, linewidth=0.5, label='Raw')
        ax1.plot(df.distance_m / 1000, df.elevation_smooth, 'b-', linewidth=1.5, label='Smoothed')

        # Plot knickpoints along top margin of the panel
        if len(knickpoints) > 0:
            ax1.scatter(knickpoints.station_m / 1000,
                       [1.02] * len(knickpoints),
                       marker='v', s=30, c='red',
                       transform=ax1.get_xaxis_transform(),
                       clip_on=False, zorder=100, label='Knickpoints')

        ax1.set_ylabel('Elevation (m)', fontsize=12)
        ax1.legend(loc='best')
        ax1.grid(True, alpha=0.3)
        ax1.set_title('Longitudinal Profile', fontsize=14, fontweight='bold')
    
    # Gradient profile
    if boulder_density is not None:
        # Color gradient by boulder density
        scatter2 = ax2.scatter(df_merged.distance_m / 1000, df_merged.gradient_abs,
                              c=df_merged['after'], s=10, alpha=0.8,
                              cmap='plasma', vmin=0)
        cbar2 = plt.colorbar(scatter2, ax=ax2)
        cbar2.set_label(f'Boulders per {bin_size}m (After)', fontsize=10)
    else:
        # Standard gradient line plot
        ax2.plot(df.distance_m / 1000, df.gradient_abs, 'g-', linewidth=1)

    ax2.axhline(df.gradient_abs.mean(), color='red', linestyle='--', linewidth=2,
                label=f'Mean = {100*df.gradient_abs.mean():.2f}%')
    ax2.set_xlabel('Distance downstream (km)', fontsize=12)
    ax2.set_ylabel('Gradient (m/m)', fontsize=12)
    ax2.legend(loc='best', fontsize=10)
    ax2.grid(True, alpha=0.3)
    ax2.set_title('Channel Gradient (colored by boulder density)' if boulder_density is not None
                  else 'Channel Gradient', fontsize=14, fontweight='bold')
    
    plt.tight_layout()
    profile_file = figures_dir / "longitudinal_profile.png"
    plt.savefig(profile_file, dpi=300, bbox_inches='tight')
    print(f"  Profile plot: {profile_file}")
    plt.close()
    
    # Figure 2: Slope-area plot (if we bin the data)
    fig, ax = plt.subplots(figsize=(8, 6))
    
    # Bin data
    bin_size = 100  # meters
    df['bin'] = (df.distance_m // bin_size) * bin_size
    binned = df.groupby('bin').agg({
        'distance_m': 'mean',
        'gradient_abs': 'mean',
        'elevation': 'mean'
    }).reset_index(drop=True)
    
    # Plot
    scatter = ax.scatter(binned.distance_m / 1000, binned.gradient_abs,
                        c=binned.elevation, s=20, alpha=0.6,
                        cmap='terrain')
    ax.set_xlabel('Distance downstream (km)', fontsize=12)
    ax.set_ylabel('Gradient (m/m)', fontsize=12)
    ax.set_yscale('log')
    ax.grid(True, alpha=0.3)
    ax.set_title('Channel Gradient vs Distance', fontsize=14, fontweight='bold')
    
    cbar = plt.colorbar(scatter, ax=ax)
    cbar.set_label('Elevation (m)', fontsize=11)
    
    plt.tight_layout()
    gradient_file = figures_dir / "gradient_profile.png"
    plt.savefig(gradient_file, dpi=300, bbox_inches='tight')
    print(f"  Gradient plot: {gradient_file}")
    plt.close()

    # Figure 3: Gradient vs Boulder Density scatter plot
    if boulder_density is not None:
        fig, ax = plt.subplots(figsize=(8, 6))

        # Merge gradient with boulder density
        df_binned = df.copy()
        df_binned['bin'] = (df_binned['distance_m'] // bin_size) * bin_size
        df_merged = df_binned.merge(boulder_density, left_on='bin', right_on='distance_m', how='inner', suffixes=('', '_boulder'))

        # Get one point per bin (use mean gradient for each bin)
        df_binned_stats = df_merged.groupby('bin').agg({
            'gradient_abs': 'mean',
            'before': 'first',
            'after': 'first'
        }).reset_index()

        # Plot before and after as different series
        ax.scatter(df_binned_stats['gradient_abs'], df_binned_stats['before'],
                  alpha=0.5, s=30, c='#3182bd', label='Before', edgecolors='none')
        ax.scatter(df_binned_stats['gradient_abs'], df_binned_stats['after'],
                  alpha=0.5, s=30, c='#e6550d', label='After', edgecolors='none')

        ax.set_xlabel('Channel Gradient (m/m)', fontsize=12)
        ax.set_ylabel(f'Boulders per {bin_size}m', fontsize=12)
        ax.set_title('Boulder Density vs Channel Gradient', fontsize=14, fontweight='bold')
        ax.legend(loc='best', fontsize=10)
        ax.grid(True, alpha=0.3)

        # Set x-axis to log scale if gradient range is large
        grad_range = df_binned_stats['gradient_abs'].max() / df_binned_stats['gradient_abs'].min()
        if grad_range > 10:
            ax.set_xscale('log')

        plt.tight_layout()
        density_gradient_file = figures_dir / "density_vs_gradient.png"
        plt.savefig(density_gradient_file, dpi=300, bbox_inches='tight')
        print(f"  Density vs gradient plot: {density_gradient_file}")
        plt.close()

    # Summary statistics by reach
    print("\n[7] Computing reach statistics...")
    reach_length = 500  # meters
    df['reach'] = (df.distance_m // reach_length) * reach_length
    
    reach_stats = df.groupby('reach').agg({
        'distance_m': 'mean',
        'elevation': ['min', 'max', 'mean'],
        'gradient_abs': ['mean', 'std', 'max']
    }).reset_index()
    
    reach_stats.columns = ['reach', 'station_m', 'elev_min', 'elev_max', 'elev_mean',
                          'grad_mean', 'grad_std', 'grad_max']
    reach_stats['elev_drop'] = reach_stats.elev_max - reach_stats.elev_min
    
    reach_file = tables_dir / "reach_statistics.csv"
    reach_stats.to_csv(reach_file, index=False)
    print(f"  Reach stats: {reach_file}")
    
    print("\n" + "="*70)
    print("ANALYSIS COMPLETE")
    print("="*70)
    print(f"\nOutput files in: {output_dir}")
    print("\nNext steps:")
    print("  1. Merge with boulder density data by station")
    print("  2. Test correlations: boulder_density ~ gradient")
    print("  3. Identify high-gradient reaches for detailed analysis")
    print("  4. Use gradient for hydraulic modeling (depth, velocity)")


# ==============================================================================
# CLI
# ==============================================================================

def main():
    parser = argparse.ArgumentParser(
        description='Analyze river centerline elevation data',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Example:
  python analyze_centerline_elevation.py \\
      --centerline Linville_center_crop.csv \\
      --output analysis_outputs/linville/

Output files:
  - centerline_with_gradient.csv: Full dataset with gradient
  - knickpoints.csv: Identified slope breaks
  - longitudinal_profile.png: Elevation and gradient plots
  - gradient_profile.png: Gradient vs distance
  - reach_statistics.csv: Summary by 500m reaches
        """
    )
    
    parser.add_argument(
        '--centerline',
        type=Path,
        required=True,
        help='Path to centerline CSV file'
    )
    
    parser.add_argument(
        '--output',
        type=Path,
        required=True,
        help='Output directory'
    )
    
    args = parser.parse_args()
    
    if not args.centerline.exists():
        parser.error(f"Centerline file not found: {args.centerline}")
    
    process_centerline(args.centerline, args.output)


if __name__ == '__main__':
    main()
