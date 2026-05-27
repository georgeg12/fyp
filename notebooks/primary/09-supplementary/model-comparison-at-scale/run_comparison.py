"""
Fit three jitter models (Simple Lognormal, Simple Weibull, LN+GPD splice) on
every dataset in the 04-06 final-validation registry, using the same chronological
75/25 train/test split as notebooks/primary/08-final-validation/final_validation.ipynb.

For each (dataset, model) pair, record:
    - AIC, KS test on train, KS test on test, Wasserstein distance between
      synthetic samples drawn from the fitted model and the held-out test data.

Output: model_comparison_full.csv (one row per dataset-model pair).

Reuses the same pipeline functions as final_validation.ipynb so the LN+GPD
rows here should match the LN+GPD rows in validation_results.csv.
"""

import sys
import pickle
import time
from io import StringIO
from contextlib import redirect_stdout
from pathlib import Path

sys.path.insert(0, "/Users/george/uni/fyp")

import logging
logging.disable(logging.WARNING)

import numpy as np
import pandas as pd
import scipy.stats as st
from joblib import Parallel, delayed

from process.data_pipeline import load_dataset, remove_outliers_iqr
from process.regime_detection import detect_all_regimes, segment_path_by_regime
from simulators.jitter_models import (
    fit_simple_lognormal,
    fit_simple_weibull,
    fit_proper_splice,
)


DATA_DIR = Path("/Users/george/uni/fyp/long-term-res/04-06")
CACHE_PATH = DATA_DIR / ".all_dfs.pkl"
OUT_DIR = Path(__file__).parent
OUT_CSV = OUT_DIR / "model_comparison_full.csv"

MIN_TRACES = 50
MIN_SAMPLES = 150
WORKERS = 8
ALPHA = 0.05
SYNTH_SEED = 42

_quiet = StringIO()


# ---------------------------------------------------------------------------
# Pipeline reproduction (mirrors final_validation.ipynb cells 3, 5, 7, 10, 11)
# ---------------------------------------------------------------------------

def load_all_dfs():
    """Mirror cell 3: discover pairs and load (or read cached) DataFrames."""
    fwd_files = sorted(DATA_DIR.glob("*-fwd.ndjson"))
    pair_names = []
    for f in fwd_files:
        name = f.stem.replace("-fwd", "")
        if (DATA_DIR / f"{name}-rev.ndjson").exists():
            pair_names.append(name)
    print(f"Found {len(pair_names)} pairs in {DATA_DIR}")

    if CACHE_PATH.exists():
        print("Loading from pickle cache...")
        with open(CACHE_PATH, "rb") as f:
            cached = pickle.load(f)
        return pair_names, cached["all_dfs"], cached["failed_pairs"]

    print("No cache found, parsing from ndjson (~20 minutes)...")
    all_dfs, failed_pairs = {}, []
    for i, name in enumerate(pair_names):
        fwd_path = DATA_DIR / f"{name}-fwd.ndjson"
        rev_path = DATA_DIR / f"{name}-rev.ndjson"
        if fwd_path.stat().st_size == 0 or rev_path.stat().st_size == 0:
            failed_pairs.append(name)
            continue
        try:
            with redirect_stdout(_quiet):
                df_fwd, df_rev = load_dataset(
                    str(fwd_path), str(rev_path), name=name, window_hours=6
                )
            all_dfs[f"{name}-fwd"] = df_fwd
            all_dfs[f"{name}-rev"] = df_rev
        except Exception:
            failed_pairs.append(name)
        if (i + 1) % 100 == 0:
            print(f"  {i+1}/{len(pair_names)} — {len(all_dfs)//2} OK, {len(failed_pairs)} failed")

    print("Saving pickle cache...")
    with open(CACHE_PATH, "wb") as f:
        pickle.dump({"all_dfs": all_dfs, "failed_pairs": failed_pairs}, f)
    return pair_names, all_dfs, failed_pairs


def classify_pair(df_fwd, df_rev):
    n_fwd = sum(1 for _, c in df_fwd["path_simplified"].value_counts().items() if c >= MIN_TRACES)
    n_rev = sum(1 for _, c in df_rev["path_simplified"].value_counts().items() if c >= MIN_TRACES)
    if n_fwd == 1 and n_rev == 1:
        return "one-one"
    if n_fwd == 1 or n_rev == 1:
        return "one-many"
    return "many-many"


def detect_regimes(loaded_pairs, all_dfs):
    """Mirror cell 7."""
    all_regimes = {}
    for i, name in enumerate(loaded_pairs):
        for direction in ["fwd", "rev"]:
            key = f"{name}-{direction}"
            with redirect_stdout(_quiet):
                all_regimes[key] = detect_all_regimes(all_dfs[key])
        if (i + 1) % 100 == 0:
            print(f"  Regime detection: {i+1}/{len(loaded_pairs)} pairs")
    return all_regimes


def collect_fit_datasets(loaded_pairs, all_dfs, classification, all_regimes):
    """Mirror cell 10: build list of fittable datasets (excludes many-many)."""

    def get_for(name, df_fwd, df_rev, regimes_fwd, regimes_rev, cls):
        datasets = []

        def add_direction(direction, df, regimes):
            path_counts = df["path_simplified"].value_counts()
            for pi, (path, count) in enumerate(path_counts.items()):
                if count < MIN_SAMPLES:
                    continue
                reg = regimes.get(path)
                if reg and not reg["is_stable"]:
                    for ri, regime in enumerate(reg["regimes"]):
                        if not regime["fittable"]:
                            continue
                        datasets.append({
                            "pair": name, "direction": direction, "cls": cls,
                            "path_idx": pi, "regime_idx": ri,
                            "df_key": f"{name}-{direction}",
                            "path": path, "regime": regime,
                        })
                else:
                    datasets.append({
                        "pair": name, "direction": direction, "cls": cls,
                        "path_idx": pi, "regime_idx": None,
                        "df_key": f"{name}-{direction}",
                        "path": path, "regime": None,
                    })

        if cls == "one-one":
            add_direction("fwd", df_fwd, regimes_fwd)
            add_direction("rev", df_rev, regimes_rev)
        elif cls == "one-many":
            n_fwd = sum(1 for _, c in df_fwd["path_simplified"].value_counts().items() if c >= MIN_TRACES)
            n_rev = sum(1 for _, c in df_rev["path_simplified"].value_counts().items() if c >= MIN_TRACES)
            if n_fwd > 1:
                add_direction("fwd", df_fwd, regimes_fwd)
            if n_rev > 1:
                add_direction("rev", df_rev, regimes_rev)
        return datasets

    fit_datasets = []
    for name in loaded_pairs:
        cls = classification[name]
        if cls == "many-many":
            continue
        fit_datasets.extend(get_for(
            name,
            all_dfs[f"{name}-fwd"], all_dfs[f"{name}-rev"],
            all_regimes[f"{name}-fwd"], all_regimes[f"{name}-rev"],
            cls,
        ))
    return fit_datasets


def clean_jitter_lower(rtt_values):
    base = rtt_values.min()
    jitter = rtt_values - base
    q1_j, q3_j = jitter.quantile(0.25), jitter.quantile(0.75)
    iqr_j = q3_j - q1_j
    jitter_lower = q1_j - 1.5 * iqr_j
    if jitter_lower > 0:
        mask = jitter >= jitter_lower
        if mask.sum() < len(rtt_values):
            return rtt_values[mask]
    return rtt_values


def extract_jitter(d, all_dfs):
    """Mirror cell 11 jitter extraction. Returns (label, jitter, windows, meta) or None."""
    df = all_dfs[d["df_key"]]
    path = d["path"]
    regime_str = f'R{d["regime_idx"]}' if d["regime_idx"] is not None else "all"
    label = f'{d["pair"]}-{d["direction"]}-P{d["path_idx"]}-{regime_str}'

    if d["regime"] is not None:
        with redirect_stdout(_quiet):
            seg = segment_path_by_regime(df, path, d["regime"])
        if seg is None:
            return None
        jitter = seg["jitter"].values
        windows = seg["burst_window"].values
        base_delay = seg["base_delay"].iloc[0]
    else:
        path_df = df[df["path_simplified"] == path].copy()
        path_df = remove_outliers_iqr(path_df)
        rtt_clean = clean_jitter_lower(path_df["end_to_end_rtt"])
        base_delay = rtt_clean.min()
        jitter = (rtt_clean - base_delay).values
        windows = path_df.loc[rtt_clean.index, "burst_window"].values

    meta = {
        "pair": d["pair"], "direction": d["direction"], "cls": d["cls"],
        "path_idx": d["path_idx"], "regime": regime_str,
        "base_delay": round(float(base_delay), 3),
    }
    return label, jitter, windows, meta


# ---------------------------------------------------------------------------
# Three-model temporal validation
# ---------------------------------------------------------------------------

MODEL_FITTERS = [
    ("Lognormal", fit_simple_lognormal),
    ("Weibull", fit_simple_weibull),
    ("LN+GPD", fit_proper_splice),
]


def temporal_validate_models(label, jitter, windows, meta):
    """Run all three models on the same chronological split. Returns list of rows."""
    data = np.asarray(jitter, dtype=float)
    win = np.asarray(windows)
    mask = data > 0
    data, win = data[mask], win[mask]

    unique_windows = np.sort(np.unique(win))
    n_windows = len(unique_windows)
    if n_windows < 4 or len(data) < 100:
        return []

    n_train_w = int(n_windows * 0.75)
    train_windows = set(unique_windows[:n_train_w])
    train_mask = np.array([w in train_windows for w in win])
    train_data, test_data = data[train_mask], data[~train_mask]
    if len(train_data) < 50 or len(test_data) < 20:
        return []

    rows = []
    for model_name, fitter in MODEL_FITTERS:
        try:
            model = fitter(train_data)
            ks_train = model.ks_test(train_data)
            ks_test = model.ks_test(test_data)
            synthetic = model.rvs(size=len(test_data), random_state=SYNTH_SEED)
            synthetic = np.maximum(synthetic, 0)
            wasserstein = st.wasserstein_distance(synthetic, test_data)
            aic = model.aic(train_data)
            row = {
                "Label": label,
                "Pair": meta["pair"], "Dir": meta["direction"], "Class": meta["cls"],
                "Path": meta["path_idx"], "Regime": meta["regime"],
                "Base_ms": meta["base_delay"],
                "Model": model_name,
                "N_train": len(train_data), "N_test": len(test_data),
                "AIC": aic,
                "KS_train_p": ks_train.pvalue,
                "KS_test_p": ks_test.pvalue,
                "Wasserstein": wasserstein,
                "Train_pass": int(ks_train.pvalue > ALPHA),
                "Test_pass": int(ks_test.pvalue > ALPHA),
                "Fit_ok": 1,
            }
        except Exception as e:
            row = {
                "Label": label,
                "Pair": meta["pair"], "Dir": meta["direction"], "Class": meta["cls"],
                "Path": meta["path_idx"], "Regime": meta["regime"],
                "Base_ms": meta["base_delay"],
                "Model": model_name,
                "N_train": len(train_data), "N_test": len(test_data),
                "AIC": np.nan, "KS_train_p": np.nan, "KS_test_p": np.nan,
                "Wasserstein": np.nan, "Train_pass": 0, "Test_pass": 0,
                "Fit_ok": 0,
            }
        rows.append(row)
    return rows


def _validate_one(label, jitter, windows, meta):
    return temporal_validate_models(label, jitter, windows, meta)


# ---------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------

def main():
    print("=" * 72)
    print("Three-model comparison at scale (LN vs Weibull vs LN+GPD)")
    print("=" * 72)

    pair_names, all_dfs, failed = load_all_dfs()
    loaded = [n for n in pair_names if n not in failed]
    print(f"Pairs candidate: {len(pair_names)}, loaded: {len(loaded)}, empty/failed: {len(failed)}")

    classification = {n: classify_pair(all_dfs[f"{n}-fwd"], all_dfs[f"{n}-rev"])
                      for n in loaded}
    cls_counts = pd.Series(classification).value_counts()
    print("Classification:", dict(cls_counts))

    print("Running regime detection...")
    t0 = time.time()
    all_regimes = detect_regimes(loaded, all_dfs)
    print(f"  done in {time.time()-t0:.0f}s")

    fit_datasets = collect_fit_datasets(loaded, all_dfs, classification, all_regimes)
    print(f"Fittable datasets (one-one + one-many): {len(fit_datasets)}")

    print("Extracting jitter...")
    extracted = []
    for d in fit_datasets:
        out = extract_jitter(d, all_dfs)
        if out is not None:
            extracted.append(out)
    print(f"  extracted: {len(extracted)}")

    print(f"Running temporal validation × 3 models with {WORKERS} workers...")
    t0 = time.time()
    raw = Parallel(n_jobs=WORKERS, verbose=1)(
        delayed(_validate_one)(label, jitter, windows, meta)
        for label, jitter, windows, meta in extracted
    )
    elapsed = time.time() - t0
    rows = [r for batch in raw for r in batch]
    print(f"  done in {elapsed:.0f}s — emitted {len(rows)} rows")

    df = pd.DataFrame(rows)
    df.to_csv(OUT_CSV, index=False)
    print(f"\nSaved {len(df)} rows to {OUT_CSV}")
    print(f"Unique datasets: {df['Label'].nunique()}")
    print(f"By model: {dict(df['Model'].value_counts())}")


if __name__ == "__main__":
    main()
