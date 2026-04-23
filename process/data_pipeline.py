"""
Data pipeline utilities for RIPE Atlas traceroute analysis.

Handles parsing, cleaning, path simplification, and jitter extraction
from raw traceroute measurements.
"""

import string
import numpy as np
import pandas as pd
from ripe.atlas.sagan import TracerouteResult


def parse_traceroute(raw_data):
    """Parse a single traceroute from raw JSON (string or dict).

    Returns list of dicts with keys: timestamp, source_ip, dest_ip,
    end_to_end_rtt, path_vector. Returns None on failure.
    """
    try:
        trace = TracerouteResult(raw_data)
        if not trace.destination_ip_responded:
            return None
        path_vector = []
        for hop in trace.hops:
            ips = list(set(pkt.origin for pkt in hop.packets if pkt.origin))
            if len(ips) == 0:
                path_vector.append("*")
            elif len(ips) == 1:
                path_vector.append(ips[0])
            else:
                path_vector.append(",".join(sorted(ips)))
        ret = []
        for pkt in trace.hops[-1].packets:
            if pkt.rtt:
                ret.append(
                    {
                        "timestamp": trace.created,
                        "source_ip": trace.source_address,
                        "dest_ip": trace.destination_address,
                        "end_to_end_rtt": pkt.rtt,
                        "path_vector": tuple(path_vector),
                    }
                )
        return ret
    except Exception:
        return None


def remove_outliers_iqr(df, column="end_to_end_rtt", multiplier=4.0,
                        lower=False):
    """Remove outliers using IQR method with given multiplier.

    By default only removes high-end outliers to preserve low RTT values
    needed for base delay estimation. Set lower=True to also remove
    anomalously low values (below Q1 - multiplier*IQR).
    """
    data = df[column].dropna()
    Q1, Q3 = data.quantile(0.25), data.quantile(0.75)
    IQR = Q3 - Q1
    upper = Q3 + multiplier * IQR
    mask = df[column] <= upper
    if lower:
        lower_bound = Q1 - multiplier * IQR
        mask = mask & (df[column] >= lower_bound)
    before = len(df)
    df_clean = df[mask].copy()
    n_removed = before - len(df_clean)
    print(
        f"    IQR filter: {before} -> {len(df_clean)} ({n_removed} removed, "
        f"upper={upper:.3f}ms{f', lower={lower_bound:.3f}ms' if lower else ''})"
    )
    return df_clean


def simplify_paths(df):
    """Replace * with canonical IPs, remove rare paths (<= 10 traces)."""
    star_positions = set()
    for path in df["path_vector"].unique():
        for i, hop in enumerate(path):
            if hop == "*":
                star_positions.add(i)

    canonical = {}
    for hop_idx in sorted(star_positions):
        ip_counts = {}
        for path in df["path_vector"]:
            if hop_idx < len(path) and path[hop_idx] != "*":
                ip = path[hop_idx]
                ip_counts[ip] = ip_counts.get(ip, 0) + 1
        if ip_counts:
            canonical[hop_idx] = max(ip_counts, key=ip_counts.get)

    def simplify(path):
        s = list(path)
        for i, hop in enumerate(s):
            if hop == "*" and i in canonical:
                s[i] = canonical[i]
        return tuple(s)

    df = df.copy()
    df["path_simplified"] = df["path_vector"].apply(simplify)

    counts = df["path_simplified"].value_counts()
    valid = counts[counts > 10].index
    before = len(df)
    df = df[df["path_simplified"].isin(valid)].copy()
    print(
        f"    Path simplification: {before} -> {len(df)} traces, " f"{len(valid)} paths"
    )
    return df


def compute_jitter(df):
    """Compute per-path base delay and jitter."""
    df = df.copy()
    base_delays = {
        p: df.loc[df["path_simplified"] == p, "end_to_end_rtt"].min()
        for p in df["path_simplified"].unique()
    }
    df["base_delay"] = df["path_simplified"].apply(lambda p: base_delays[p])
    df["jitter"] = df["end_to_end_rtt"] - df["base_delay"]
    return df


def _assign_window(t, window_hours):
    """Assign a timestamp to its time window."""
    if window_hours == 1:
        return t.replace(minute=0, second=0, microsecond=0)
    hour_bin = (t.hour // window_hours) * window_hours
    return t.replace(hour=hour_bin, minute=0, second=0, microsecond=0)


def load_dataset(fwd_file, rev_file, name="", window_hours=1):
    """Load, clean, simplify, compute jitter for one measurement campaign.

    Args:
        window_hours: Size of time windows in hours for burst grouping.
            Use 1 for active measurements (1h windows),
            6 for passive anchor mesh data (6h windows).
    """
    print(f"\n{'='*60}")
    print(f"Loading {name}")
    print(f"{'='*60}")

    fwd_data, rev_data = [], []
    with open(fwd_file) as f:
        for line in f:
            result = parse_traceroute(line)
            if result:
                fwd_data.extend(result)
    with open(rev_file) as f:
        for line in f:
            result = parse_traceroute(line)
            if result:
                rev_data.extend(result)

    df_fwd = pd.DataFrame(fwd_data)
    df_rev = pd.DataFrame(rev_data)
    print(f"  Parsed: {len(df_fwd)} fwd, {len(df_rev)} rev")

    print("  Forward:")
    df_fwd = remove_outliers_iqr(df_fwd)
    print("  Reverse:")
    df_rev = remove_outliers_iqr(df_rev)

    for df in [df_fwd, df_rev]:
        df["burst_window"] = df["timestamp"].apply(
            lambda t: _assign_window(t, window_hours)
        )

    print("  Forward:")
    df_fwd = simplify_paths(df_fwd)
    print("  Reverse:")
    df_rev = simplify_paths(df_rev)

    df_fwd = compute_jitter(df_fwd)
    df_rev = compute_jitter(df_rev)

    print(
        f"  Final: {len(df_fwd)} fwd ({df_fwd['path_simplified'].nunique()} paths), "
        f"{len(df_rev)} rev ({df_rev['path_simplified'].nunique()} paths)"
    )
    return df_fwd, df_rev


def get_label(n):
    """Convert integer index to alphabetic label (0->A, 1->B, ..., 26->AA)."""
    label = ""
    while True:
        label = string.ascii_uppercase[n % 26] + label
        n = (n // 26) - 1
        if n < 0:
            break
    return label


def extract_per_path_jitter(df, dataset_prefix, direction):
    """Extract per-path jitter arrays from a processed DataFrame.

    Returns dict of {key: {data, windows, label, n}} for each path.
    """
    datasets = {}
    path_counts = df["path_simplified"].value_counts()

    for i, (path, count) in enumerate(path_counts.items()):
        mask = (df["path_simplified"] == path) & (df["jitter"] >= 0)
        jitter = df.loc[mask, "jitter"].values
        windows = df.loc[mask, "burst_window"].values

        path_label = get_label(i) if len(path_counts) > 1 else ""
        suffix = f"-{path_label}" if path_label else ""
        key = f"{dataset_prefix}-{direction}{suffix}"

        datasets[key] = {
            "data": jitter,
            "windows": windows,
            "label": f"{dataset_prefix} {direction.title()}"
            + (f" {path_label}" if path_label else ""),
            "n": len(jitter),
        }
    return datasets
