"""
Changepoint-based regime detection for per-path RTT data.

Detects base-delay regime changes within a single IP path using PELT
(Pruned Exact Linear Time) changepoint detection. This handles the case
where the same path reappears with a shifted base delay, producing
multimodal jitter that fails distribution fitting.

Integrates after per-path splitting in the pipeline.
"""

import numpy as np
import ruptures as rpt

from process.data_pipeline import remove_outliers_iqr


def _refine_breakpoint(values, bkp, radius, lo_clip=None, hi_clip=None):
    """Snap a PELT breakpoint to the largest consecutive step nearby.

    PELT identifies *whether* a changepoint exists but often places the
    boundary ~1 window after the actual step.  This searches within
    ±radius of the raw index and returns the position of the largest
    absolute step (i.e. the index where the new segment should start).
    """
    lo = max(1, bkp - radius)
    hi = min(len(values), bkp + radius + 1)
    if lo_clip is not None:
        lo = max(lo, lo_clip)
    if hi_clip is not None:
        hi = min(hi, hi_clip)
    if lo >= hi:
        return bkp
    best_idx = bkp
    best_diff = 0
    for i in range(lo, hi):
        diff = abs(values[i] - values[i - 1])
        if diff > best_diff:
            best_diff = diff
            best_idx = i
    return best_idx


def _refine_breakpoints(values, inner_bkps, radius=3):
    """Refine breakpoints left-to-right, simulating inline placement.

    Each breakpoint's search window is clipped so it cannot overlap with
    the previous refined breakpoint (lower bound) or extend past the
    midpoint to the next PELT breakpoint (upper bound).  This prevents
    two adjacent breakpoints from snapping to the same step.
    """
    refined = []
    for k, bkp in enumerate(inner_bkps):
        lo_clip = (refined[-1] + 1) if refined else None
        hi_clip = None
        if k + 1 < len(inner_bkps):
            hi_clip = (bkp + inner_bkps[k + 1]) // 2 + 1
        r = _refine_breakpoint(values, bkp, radius,
                               lo_clip=lo_clip, hi_clip=hi_clip)
        if not refined or r != refined[-1]:
            refined.append(r)
    return refined


def _single_regime(path_df, windows):
    """Return a single-regime result dict."""
    return {
        'regimes': [{
            'start': windows[0], 'end': None,
            'n_windows': len(windows), 'n_samples': len(path_df),
            'base_delay': round(float(path_df['end_to_end_rtt'].min()), 3),
            'fittable': True,
        }],
        'changepoints': [],
        'is_stable': True,
    }


def detect_regimes_per_path(df, path, pen=1.5, min_windows=4, min_samples=150,
                            min_shift_ms=0.2, refine=True, refine_radius=3):
    """Detect base-delay regime changes for a single path using PELT.

    Args:
        df: Full direction DataFrame (with burst_window, path_simplified, end_to_end_rtt)
        path: The specific path_simplified value to analyse
        pen: PELT penalty parameter (higher = fewer changepoints)
        min_windows: Minimum windows for a regime to be fittable
        min_samples: Minimum samples for a regime to be fittable
        min_shift_ms: Minimum base-delay difference to keep a changepoint
        refine: Snap PELT breakpoints to the largest step in a neighborhood
        refine_radius: How many windows either side to search when refining

    Returns dict with:
        regimes: list of {start, end, n_windows, n_samples, base_delay, fittable}
        changepoints: list of burst_window timestamps
        is_stable: True if single regime
    """
    path_df = df[df['path_simplified'] == path]
    win_med = path_df.groupby('burst_window')['end_to_end_rtt'].median().sort_index()
    windows = win_med.index
    values = win_med.values
    n = len(values)

    if n < 6:
        return _single_regime(path_df, windows)

    algo = rpt.Pelt(model='l2', min_size=2).fit(values)
    bkps = algo.predict(pen=pen)
    inner_bkps = [b for b in bkps if b < n]

    if len(inner_bkps) == 0:
        return _single_regime(path_df, windows)

    if refine:
        inner_bkps = _refine_breakpoints(values, inner_bkps, radius=refine_radius)

    if len(inner_bkps) == 0:
        return _single_regime(path_df, windows)

    changepoint_windows = [windows[b] for b in inner_bkps]

    boundaries = [windows[0]] + list(changepoint_windows) + [None]
    regimes = []
    for seg_i in range(len(boundaries) - 1):
        start = boundaries[seg_i]
        end = boundaries[seg_i + 1]

        if end is not None:
            mask = (path_df['burst_window'] >= start) & (path_df['burst_window'] < end)
            win_mask = (windows >= start) & (windows < end)
        else:
            mask = path_df['burst_window'] >= start
            win_mask = windows >= start

        seg = path_df[mask]
        seg_n_windows = int(win_mask.sum())
        seg_n_samples = len(seg)
        seg_base = float(seg['end_to_end_rtt'].min()) if seg_n_samples > 0 else np.nan
        seg_median = float(seg['end_to_end_rtt'].median()) if seg_n_samples > 0 else np.nan
        fittable = (seg_n_windows >= min_windows) and (seg_n_samples >= min_samples)

        regimes.append({
            'start': start, 'end': end,
            'n_windows': seg_n_windows,
            'n_samples': seg_n_samples,
            'base_delay': round(seg_base, 3) if not np.isnan(seg_base) else None,
            'median_rtt': round(seg_median, 3) if not np.isnan(seg_median) else None,
            'fittable': fittable,
        })

    # Merge adjacent regimes with similar median RTT.
    # Use median (not min) because PELT detects shifts in the median signal —
    # min RTT can be similar across regimes even when the distribution has shifted.
    final_regimes = [regimes[0]]
    final_cps = []
    for idx in range(1, len(regimes)):
        prev = final_regimes[-1]
        curr = regimes[idx]
        if (prev['median_rtt'] is not None and curr['median_rtt'] is not None
                and abs(prev['median_rtt'] - curr['median_rtt']) < min_shift_ms):
            new_end = curr['end']
            if new_end is not None:
                m = (path_df['burst_window'] >= prev['start']) & (path_df['burst_window'] < new_end)
                wm = (windows >= prev['start']) & (windows < new_end)
            else:
                m = path_df['burst_window'] >= prev['start']
                wm = windows >= prev['start']
            seg = path_df[m]
            final_regimes[-1] = {
                'start': prev['start'], 'end': new_end,
                'n_windows': int(wm.sum()),
                'n_samples': len(seg),
                'base_delay': round(float(seg['end_to_end_rtt'].min()), 3),
                'median_rtt': round(float(seg['end_to_end_rtt'].median()), 3),
                'fittable': (wm.sum() >= min_windows) and (len(seg) >= min_samples),
            }
        else:
            final_regimes.append(curr)
            if idx - 1 < len(changepoint_windows):
                final_cps.append(changepoint_windows[idx - 1])

    return {
        'regimes': final_regimes,
        'changepoints': final_cps,
        'is_stable': len(final_regimes) == 1,
    }


def detect_all_regimes(df, pen=1.5, min_traces=50, refine=True, refine_radius=3):
    """Run regime detection on all paths in a direction DataFrame.

    Args:
        df: Direction DataFrame from load_dataset (with path_simplified, burst_window, etc.)
        pen: PELT penalty
        min_traces: Skip paths with fewer traces than this
        refine: Snap PELT breakpoints to the largest step in a neighborhood
        refine_radius: How many windows either side to search when refining

    Returns dict keyed by path tuple → regime detection result
    """
    results = {}
    for path in df['path_simplified'].unique():
        count = (df['path_simplified'] == path).sum()
        if count < min_traces:
            continue
        results[path] = detect_regimes_per_path(df, path, pen=pen,
                                                 refine=refine, refine_radius=refine_radius)
    return results


def segment_path_by_regime(df, path, regime):
    """Extract and clean data for a single regime of a path.

    Re-runs IQR outlier removal and recomputes base_delay and jitter
    within the regime boundaries.

    Returns:
        Cleaned DataFrame with updated base_delay and jitter columns,
        or None if too few samples after cleaning.
    """
    path_df = df[df['path_simplified'] == path]
    start = regime['start']
    end = regime['end']

    if end is not None:
        mask = (path_df['burst_window'] >= start) & (path_df['burst_window'] < end)
    else:
        mask = path_df['burst_window'] >= start

    seg = path_df[mask].copy()
    seg = remove_outliers_iqr(seg)

    if len(seg) < 100:
        return None

    # Two-pass: compute jitter, filter low-jitter outliers from boundary
    # contamination, then recompute base_delay from cleaned data.
    seg_base = seg['end_to_end_rtt'].min()
    seg['jitter'] = seg['end_to_end_rtt'] - seg_base
    q1_j = seg['jitter'].quantile(0.25)
    q3_j = seg['jitter'].quantile(0.75)
    iqr_j = q3_j - q1_j
    jitter_lower = q1_j - 1.5 * iqr_j
    if jitter_lower > 0:
        n_before = len(seg)
        seg = seg[seg['jitter'] >= jitter_lower].copy()
        if len(seg) < n_before:
            print(f"    Jitter lower filter: {n_before} -> {len(seg)} "
                  f"({n_before - len(seg)} removed, threshold={jitter_lower:.4f}ms)")
        seg_base = seg['end_to_end_rtt'].min()

    if len(seg) < 100:
        return None

    seg['base_delay'] = seg_base
    seg['jitter'] = seg['end_to_end_rtt'] - seg_base
    return seg
