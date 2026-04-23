"""
Parallel fetcher for anchor mesh pairs.

Reads pairs from mesh_pairs.json and fetches them using a process pool.
Supports resume via .done marker files.

Usage:
    python atlas_schedule/fetch_parallel.py --workers 8
    python atlas_schedule/fetch_parallel.py --workers 4 --start 2026-03-20T00:00:00Z --stop 2026-04-03T00:00:00Z
"""

import argparse
import json
import time
import sys
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor, as_completed
from datetime import datetime, timezone
from pathlib import Path

from fetch_anchor_mesh import fetch_and_save


def fetch_pair(pair, label, output_dir, start_time, stop_time):
    """Fetch one pair (both directions). Called in a worker process."""
    a = pair["anchor_a"]
    b = pair["anchor_b"]

    fwd_path = Path(output_dir) / f"{label}-fwd.ndjson"
    rev_path = Path(output_dir) / f"{label}-rev.ndjson"

    try:
        fwd_count = fetch_and_save(
            b["msm_id"], a["probe_id"], str(fwd_path),
            start_time=start_time, stop_time=stop_time,
        )
        rev_count = fetch_and_save(
            a["msm_id"], b["probe_id"], str(rev_path),
            start_time=start_time, stop_time=stop_time,
        )
        return label, fwd_count, rev_count, None
    except Exception as e:
        return label, 0, 0, str(e)


def main():
    parser = argparse.ArgumentParser(description="Parallel anchor mesh fetcher")
    parser.add_argument("--workers", type=int, default=8,
                        help="Number of parallel workers (default: 8)")
    parser.add_argument("--pairs-file", default="atlas_schedule/mesh_pairs.json",
                        help="Path to mesh_pairs.json")
    parser.add_argument("--output-dir", default="long-term-res/04-06",
                        help="Output directory")
    parser.add_argument("--start", default="2026-03-20T00:00:00Z",
                        help="Start time ISO 8601")
    parser.add_argument("--stop", default="2026-04-03T00:00:00Z",
                        help="Stop time ISO 8601")
    args = parser.parse_args()

    start_time = datetime.fromisoformat(args.start.replace("Z", "+00:00"))
    stop_time = datetime.fromisoformat(args.stop.replace("Z", "+00:00"))

    Path(args.output_dir).mkdir(parents=True, exist_ok=True)

    with open(args.pairs_file) as f:
        data = json.load(f)

    pairs = data["pairs"]

    # Deduplicate labels (same logic as generate_fetch_script)
    label_counts = defaultdict(int)
    labelled = []
    for p in pairs:
        base = p["label"]
        label_counts[base] += 1
        count = label_counts[base]
        labelled.append((f"{base}-{count}" if count > 1 else base, p))

    multi = {k for k, v in label_counts.items() if v > 1}
    final_pairs = []
    seen = set()
    for label, p in labelled:
        if label in multi and label not in seen:
            label = f"{label}-1"
        seen.add(p["label"])
        final_pairs.append((label, p))

    # Filter out already-done pairs
    todo = []
    skipped = 0
    for label, p in final_pairs:
        done_file = Path(args.output_dir) / f".{label}.done"
        if done_file.exists():
            skipped += 1
        else:
            todo.append((label, p))

    print(f"Total pairs: {len(final_pairs)}")
    print(f"Already done: {skipped}")
    print(f"To fetch: {len(todo)}")
    print(f"Workers: {args.workers}")
    print(f"Window: {args.start} to {args.stop}")
    print()

    if not todo:
        print("Nothing to fetch!")
        return

    completed = 0
    failed = 0
    t0 = time.time()

    with ProcessPoolExecutor(max_workers=args.workers) as pool:
        futures = {
            pool.submit(fetch_pair, p, label, args.output_dir, start_time, stop_time): label
            for label, p in todo
        }

        for future in as_completed(futures):
            label, fwd_n, rev_n, error = future.result()
            done_file = Path(args.output_dir) / f".{label}.done"

            if error:
                failed += 1
                print(f"  FAIL {label}: {error}")
            else:
                done_file.touch()
                completed += 1

            elapsed = time.time() - t0
            total_done = completed + failed
            rate = total_done / elapsed * 60 if elapsed > 0 else 0
            eta = (len(todo) - total_done) / (total_done / elapsed) if total_done > 0 else 0
            print(f"  [{total_done}/{len(todo)}] {label}: "
                  f"fwd={fwd_n}, rev={rev_n} "
                  f"({rate:.1f} pairs/min, ETA {eta/60:.0f}min)")

    elapsed = time.time() - t0
    print(f"\n{'='*50}")
    print(f"DONE in {elapsed/60:.1f} minutes")
    print(f"  Completed: {completed}")
    print(f"  Failed: {failed}")
    print(f"  Skipped (already done): {skipped}")

    # Report empty files
    empty = list(Path(args.output_dir).glob("*.ndjson"))
    empty = [f.name for f in empty if f.stat().st_size == 0]
    if empty:
        print(f"  Empty files: {len(empty)}")


if __name__ == "__main__":
    main()
