"""
Fetch bidirectional traceroute data from the RIPE Atlas anchor mesh.

Usage:
    python fetch_anchor_mesh.py --probe-a 7616 --probe-b 7022 \
        --ip-a 145.220.0.55 --ip-b 185.70.144.118 \
        --days 10 --output-dir ../long-term-res/02-23
"""

import argparse
import json
import time
import requests
from datetime import datetime, timedelta, timezone
from pathlib import Path

ATLAS_BASE = "https://atlas.ripe.net/api/v2"


def find_mesh_measurement(target_ip):
    """Find the active anchor mesh traceroute measurement targeting an IP."""
    url = (f"{ATLAS_BASE}/measurements/"
           f"?target_ip={target_ip}&type=traceroute&status=2&format=json&page_size=10")
    resp = requests.get(url)
    resp.raise_for_status()
    data = resp.json()

    for m in data.get("results", []):
        desc = m.get("description", "")
        if "Anchoring Mesh Measurement" in desc and m.get("interval") == 900:
            print(f"  Found: msm_id={m['id']} desc='{desc[:80]}' "
                  f"proto={m['protocol']} participants={m.get('participant_count')}")
            return m["id"]

    # Fallback: any active traceroute with 900s interval
    for m in data.get("results", []):
        if m.get("interval") == 900:
            desc = m.get("description", "")
            print(f"  Fallback: msm_id={m['id']} desc='{desc[:80]}' "
                  f"proto={m['protocol']} participants={m.get('participant_count')}")
            return m["id"]

    print(f"  No mesh traceroute found for {target_ip}")
    for m in data.get("results", [])[:5]:
        print(f"    id={m['id']} desc='{m.get('description','')[:60]}' "
              f"interval={m.get('interval')} status={m['status']['name']}")
    return None


def fetch_and_save(msm_id, probe_id, output_path, days=10,
                   start_time=None, stop_time=None):
    """Fetch measurement results in daily chunks and write ndjson.

    Args:
        start_time: Optional start datetime (overrides days-based calculation).
        stop_time: Optional stop datetime (overrides days-based calculation).
    """
    if start_time and stop_time:
        start = start_time
        stop = stop_time
    else:
        stop = datetime.now(timezone.utc).replace(hour=0, minute=0, second=0, microsecond=0)
        start = stop - timedelta(days=days)

    total = 0
    with open(output_path, "w") as f:
        current = start
        while current < stop:
            day_end = min(current + timedelta(days=1), stop)
            url = (f"{ATLAS_BASE}/measurements/{msm_id}/results/"
                   f"?probe_ids={probe_id}"
                   f"&start={int(current.timestamp())}"
                   f"&stop={int(day_end.timestamp())}"
                   f"&format=json")

            resp = requests.get(url)
            resp.raise_for_status()
            data = resp.json()

            for record in data:
                f.write(json.dumps(record) + "\n")

            total += len(data)
            print(f"  {current.strftime('%Y-%m-%d')}: {len(data)} results (total: {total})")

            current = day_end
            time.sleep(0.2)

    print(f"\nSaved {total} results to {output_path}")
    return total


def main():
    parser = argparse.ArgumentParser(description="Fetch anchor mesh traceroute data")
    parser.add_argument("--probe-a", type=int, required=True, help="Probe ID of anchor A")
    parser.add_argument("--probe-b", type=int, required=True, help="Probe ID of anchor B")
    parser.add_argument("--ip-a", required=True, help="IPv4 address of anchor A")
    parser.add_argument("--ip-b", required=True, help="IPv4 address of anchor B")
    parser.add_argument("--msm-fwd", type=int, default=None,
                        help="Forward measurement ID (auto-discovered if omitted)")
    parser.add_argument("--msm-rev", type=int, default=None,
                        help="Reverse measurement ID (auto-discovered if omitted)")
    parser.add_argument("--days", type=int, default=10, help="Number of days to fetch")
    parser.add_argument("--start", type=str, default=None,
                        help="Start time ISO 8601 (e.g. 2025-02-20T00:00:00Z). Overrides --days")
    parser.add_argument("--stop", type=str, default=None,
                        help="Stop time ISO 8601 (e.g. 2025-03-02T00:00:00Z). Overrides --days")
    parser.add_argument("--output-dir", required=True, help="Output directory for ndjson files")
    parser.add_argument("--name-fwd", required=True, help="Filename for forward ndjson (e.g. aulo)")
    parser.add_argument("--name-rev", required=True, help="Filename for reverse ndjson (e.g. loau)")
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    # Discover measurement IDs if not provided
    fwd_msm = args.msm_fwd
    rev_msm = args.msm_rev

    if fwd_msm is None:
        print(f"Discovering forward measurement (target: {args.ip_b}) ...")
        fwd_msm = find_mesh_measurement(args.ip_b)
        if fwd_msm is None:
            raise SystemExit("Could not find forward mesh measurement")

    if rev_msm is None:
        print(f"Discovering reverse measurement (target: {args.ip_a}) ...")
        rev_msm = find_mesh_measurement(args.ip_a)
        if rev_msm is None:
            raise SystemExit("Could not find reverse mesh measurement")

    print(f"\nForward (A->B): msm_id={fwd_msm}, probe={args.probe_a}")
    print(f"Reverse (B->A): msm_id={rev_msm}, probe={args.probe_b}")

    fwd_path = out_dir / f"{args.name_fwd}.ndjson"
    rev_path = out_dir / f"{args.name_rev}.ndjson"

    start_time = None
    stop_time = None
    if args.start and args.stop:
        start_time = datetime.fromisoformat(args.start.replace("Z", "+00:00"))
        stop_time = datetime.fromisoformat(args.stop.replace("Z", "+00:00"))

    print(f"\nFetching {args.days} days of forward data ...")
    fwd_count = fetch_and_save(fwd_msm, args.probe_a, fwd_path, days=args.days,
                               start_time=start_time, stop_time=stop_time)

    print(f"\nFetching {args.days} days of reverse data ...")
    rev_count = fetch_and_save(rev_msm, args.probe_b, rev_path, days=args.days,
                               start_time=start_time, stop_time=stop_time)

    print(f"\nDone: {fwd_count} forward, {rev_count} reverse traces")
    print(f"Output: {fwd_path}, {rev_path}")


if __name__ == "__main__":
    main()
