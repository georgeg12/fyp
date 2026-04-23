"""
Reusable statistical comparison functions for active vs passive analysis.

Provides fitting, summarization, bootstrap CIs, and group comparison tests.
"""

import numpy as np
import scipy.stats as st
from simulators.jitter_models import fit_proper_splice


def fit_and_summarize(jitter_array, name=""):
    """Fit LN+GPD splice to jitter data and return a summary dict.

    Returns dict with: name, n, model, params, ks_stat, ks_pvalue,
    aic, cov, skewness, kurtosis, tail_ratio (P95/P50).
    """
    data = np.asarray(jitter_array, dtype=float)
    data = data[data > 0]

    model = fit_proper_splice(data)
    ks_result = model.ks_test(data)
    aic = model.aic(data)

    p50 = np.percentile(data, 50)
    p95 = np.percentile(data, 95)
    tail_ratio = p95 / p50 if p50 > 0 else np.inf
    u_pct = float(np.searchsorted(np.sort(data), model.u) / len(data) * 100)

    return {
        "name": name,
        "n": len(data),
        "model": model,
        "sigma_ln": model.sigma_ln,
        "loc_ln": model.loc_ln,
        "scale_ln": model.scale_ln,
        "u": model.u,
        "u_pct": u_pct,
        "xi_gpd": model.xi_gpd,
        "beta_gpd": model.beta_gpd,
        "ks_stat": ks_result.statistic,
        "ks_pvalue": ks_result.pvalue,
        "aic": aic,
        "cov": np.std(data) / np.mean(data) if np.mean(data) > 0 else np.inf,
        "skewness": float(st.skew(data)),
        "kurtosis": float(st.kurtosis(data)),
        "tail_ratio": tail_ratio,
        "mean": np.mean(data),
        "std": np.std(data),
    }


def compare_shape_statistics(active_summaries, passive_summaries):
    """Run Mann-Whitney U tests on shape statistics between groups.

    Returns dict of {statistic_name: (U, p_value, active_median, passive_median)}.
    """
    stats_to_compare = ["cov", "skewness", "kurtosis", "tail_ratio"]
    results = {}

    for stat in stats_to_compare:
        active_vals = [s[stat] for s in active_summaries]
        passive_vals = [s[stat] for s in passive_summaries]

        if len(active_vals) < 2 or len(passive_vals) < 2:
            results[stat] = (np.nan, np.nan, np.nan, np.nan)
            continue

        try:
            u_stat, p_val = st.mannwhitneyu(
                active_vals, passive_vals, alternative="two-sided"
            )
        except ValueError:
            u_stat, p_val = np.nan, np.nan

        results[stat] = (
            u_stat,
            p_val,
            np.median(active_vals),
            np.median(passive_vals),
        )

    return results


def temporal_validate(jitter_data, window_labels, train_frac=0.75, alpha=0.05, seed=42):
    """Fit LN+GPD splice on chronological train split, evaluate on test.

    Splits data by time windows (75/25 chronological), fits on train,
    evaluates KS test on train/test/synthetic, computes Wasserstein distance.

    Args:
        jitter_data: 1D array of positive jitter values.
        window_labels: array of window identifiers (same length), for splitting.
        train_frac: fraction of windows for training (default 0.75).
        alpha: KS significance level (default 0.05).
        seed: random state for synthetic sampling.

    Returns:
        dict with model, counts, KS stats, Wasserstein distance, and model params.
        Returns None if insufficient data.
    """
    data = np.asarray(jitter_data, dtype=float)
    windows = np.asarray(window_labels)

    # Filter to positive jitter
    mask = data > 0
    data = data[mask]
    windows = windows[mask]

    unique_windows = np.sort(np.unique(windows))
    n_windows = len(unique_windows)

    if n_windows < 4 or len(data) < 100:
        return None

    # Chronological 75/25 split
    n_train_w = int(n_windows * train_frac)
    train_windows = set(unique_windows[:n_train_w])
    train_mask = np.array([w in train_windows for w in windows])

    train_data = data[train_mask]
    test_data = data[~train_mask]

    if len(train_data) < 50 or len(test_data) < 20:
        return None

    # Fit on training data
    try:
        model = fit_proper_splice(train_data)
    except Exception:
        return None

    # Evaluate
    ks_train = model.ks_test(train_data)
    ks_test = model.ks_test(test_data)

    synthetic = model.rvs(size=len(test_data), random_state=seed)
    synthetic = np.maximum(synthetic, 0)

    ks_synth = st.ks_2samp(synthetic, test_data)
    wasserstein = st.wasserstein_distance(synthetic, test_data)

    return {
        "model": model,
        "n_train": len(train_data),
        "n_test": len(test_data),
        "n_windows_train": n_train_w,
        "n_windows_test": n_windows - n_train_w,
        "sigma_ln": model.sigma_ln,
        "loc_ln": model.loc_ln,
        "scale_ln": model.scale_ln,
        "u": model.u,
        "xi_gpd": model.xi_gpd,
        "beta_gpd": model.beta_gpd,
        "ks_train_stat": ks_train.statistic,
        "ks_train_p": ks_train.pvalue,
        "ks_test_stat": ks_test.statistic,
        "ks_test_p": ks_test.pvalue,
        "ks_synth_stat": ks_synth.statistic,
        "ks_synth_p": ks_synth.pvalue,
        "wasserstein": wasserstein,
        "train_pass": ks_train.pvalue > alpha,
        "test_pass": ks_test.pvalue > alpha,
        "synth_pass": ks_synth.pvalue > alpha,
        "train_data": train_data,
        "test_data": test_data,
        "synthetic": synthetic,
    }


def bootstrap_params(jitter_array, n_boot=200, seed=42):
    """Bootstrap 95% CIs for LN+GPD splice parameters.

    Returns dict of {param_name: (lower, median, upper)}.
    """
    data = np.asarray(jitter_array, dtype=float)
    data = data[data > 0]
    rng = np.random.default_rng(seed)

    param_names = ["sigma_ln", "loc_ln", "scale_ln", "u", "xi_gpd", "beta_gpd"]
    boot_params = {p: [] for p in param_names}

    for _ in range(n_boot):
        sample = rng.choice(data, size=len(data), replace=True)
        try:
            model = fit_proper_splice(sample)
            for p in param_names:
                boot_params[p].append(getattr(model, p))
        except Exception:
            continue

    results = {}
    for p in param_names:
        vals = np.array(boot_params[p])
        if len(vals) > 0:
            results[p] = (
                float(np.percentile(vals, 2.5)),
                float(np.median(vals)),
                float(np.percentile(vals, 97.5)),
            )
        else:
            results[p] = (np.nan, np.nan, np.nan)

    return results
