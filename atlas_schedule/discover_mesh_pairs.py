"""
Discover all available bidirectional anchor mesh pairs in RIPE Atlas.

Steps:
1. Fetch all active IPv4 anchors from RIPE Atlas API
2. For each anchor, find the mesh measurement targeting it
3. Select diverse pairs (one per country combination by default)
4. Output to mesh_pairs.json for use by fetch scripts

Usage:
    python discover_mesh_pairs.py
    python discover_mesh_pairs.py --region europe --max-per-cc 2
    python discover_mesh_pairs.py --region all
"""

import argparse
import json
import time
import requests
import sys
from collections import defaultdict
from pathlib import Path

ATLAS_BASE = "https://atlas.ripe.net/api/v2"

EUROPEAN_COUNTRIES = {
    "AL", "AT", "BA", "BE", "BG", "CH", "CY", "CZ", "DE", "DK",
    "EE", "ES", "FI", "FR", "GB", "GR", "HR", "HU", "IE", "IS",
    "IT", "LT", "LU", "LV", "ME", "MK", "MT", "NL", "NO", "PL",
    "PT", "RO", "RS", "SE", "SI", "SK", "TR", "UA",
}


def fetch_all_anchors():
    """Fetch all anchors from RIPE Atlas API (paginated)."""
    anchors = []
    url = f"{ATLAS_BASE}/anchors/?format=json&page_size=500"
    page = 0
    while url:
        resp = requests.get(url)
        resp.raise_for_status()
        data = resp.json()
        anchors.extend(data["results"])
        url = data.get("next")
        page += 1
        print(f"  Page {page}: {len(anchors)} anchors so far")
        time.sleep(0.3)
    return anchors


def find_mesh_measurement_quiet(target_ip):
    """Find the mesh measurement targeting an IP. Returns (msm_id, participant_count) or (None, 0)."""
    url = (f"{ATLAS_BASE}/measurements/"
           f"?target_ip={target_ip}&type=traceroute&status=2&format=json&page_size=10")
    try:
        resp = requests.get(url, timeout=15)
        resp.raise_for_status()
    except requests.RequestException:
        return None, 0

    data = resp.json()

    for m in data.get("results", []):
        desc = m.get("description", "")
        if "Anchoring Mesh Measurement" in desc and m.get("interval") == 900:
            return m["id"], m.get("participant_count", 0)

    for m in data.get("results", []):
        if m.get("interval") == 900:
            return m["id"], m.get("participant_count", 0)

    return None, 0


def select_pairs(meshable, max_per_cc=1):
    """Select diverse pairs: up to max_per_cc pairs per country combination.

    For same-country pairs, only include if there are 2+ anchors in that country.
    Picks anchors in different ASNs when possible.
    """
    by_country = defaultdict(list)
    for a in meshable:
        by_country[a["country"]].append(a)

    pairs = []
    countries = sorted(by_country.keys())

    for i, cc_a in enumerate(countries):
        for cc_b in countries[i:]:
            anchors_a = by_country[cc_a]
            anchors_b = by_country[cc_b]

            if cc_a == cc_b:
                # Same-country: need at least 2 anchors, pick from different ASNs
                if len(anchors_a) < 2:
                    continue
                candidates = []
                for ia, a in enumerate(anchors_a):
                    for b in anchors_a[ia + 1:]:
                        same_as = (a["as_v4"] == b["as_v4"])
                        candidates.append((a, b, same_as))
                # Prefer different ASNs
                candidates.sort(key=lambda x: x[2])
                for a, b, _ in candidates[:max_per_cc]:
                    pairs.append(_make_pair(a, b))
            else:
                # Cross-country: pick pairs preferring different ASNs
                candidates = []
                for a in anchors_a:
                    for b in anchors_b:
                        same_as = (a["as_v4"] == b["as_v4"])
                        candidates.append((a, b, same_as))
                candidates.sort(key=lambda x: x[2])
                for a, b, _ in candidates[:max_per_cc]:
                    pairs.append(_make_pair(a, b))

    return pairs


def _make_pair(a, b):
    cc_a = a["country"].lower()
    cc_b = b["country"].lower()
    return {
        "label": f"{cc_a}-{cc_b}",
        "anchor_a": {
            "probe_id": a["probe_id"],
            "ip_v4": a["ip_v4"],
            "country": a["country"],
            "city": a["city"],
            "as_v4": a["as_v4"],
            "msm_id": a["msm_id"],
        },
        "anchor_b": {
            "probe_id": b["probe_id"],
            "ip_v4": b["ip_v4"],
            "country": b["country"],
            "city": b["city"],
            "as_v4": b["as_v4"],
            "msm_id": b["msm_id"],
        },
    }


def generate_fetch_script(pairs, output_dir, start, stop, script_path):
    """Generate a bash fetch script for the selected pairs."""
    # Deduplicate labels with numeric suffixes
    label_counts = defaultdict(int)
    labelled_pairs = []
    for p in pairs:
        base_label = p["label"]
        label_counts[base_label] += 1
        count = label_counts[base_label]
        if count == 1:
            label = base_label
        else:
            label = f"{base_label}-{count}"
        labelled_pairs.append((label, p))

    # Fix first occurrences that have duplicates
    multi_labels = {k for k, v in label_counts.items() if v > 1}
    final_pairs = []
    seen = set()
    for label, p in labelled_pairs:
        if label in multi_labels and label not in seen:
            label = f"{label}-1"
        seen.add(p["label"])
        final_pairs.append((label, p))

    lines = [
        "#!/bin/bash",
        f"# Auto-generated fetch script for {len(final_pairs)} anchor mesh pairs",
        f"# Generated: {time.strftime('%Y-%m-%d %H:%M:%S')}",
        f"# Time window: {start} to {stop}",
        f"# Supports resume: skips pairs where both files already exist and are non-empty",
        "",
        'cd "$(dirname "$0")/../.."',
        "source .venv/bin/activate",
        "",
        "FETCHED=0",
        "SKIPPED=0",
        "FAILED=0",
        "",
    ]

    for label, p in final_pairs:
        a = p["anchor_a"]
        b = p["anchor_b"]
        done_file = f"{output_dir}/.{label}.done"
        lines.append(f"# {label.upper()}: {a['city']}, {a['country']} -> {b['city']}, {b['country']}")
        lines.append(f"# AS{a['as_v4']} -> AS{b['as_v4']}")
        lines.append(f'if [ -f "{done_file}" ]; then')
        lines.append(f'    echo "SKIP {label}: already fetched"')
        lines.append(f"    SKIPPED=$((SKIPPED + 1))")
        lines.append(f"else")
        lines.append(f"    python atlas_schedule/fetch_anchor_mesh.py \\")
        lines.append(f"        --probe-a {a['probe_id']} --probe-b {b['probe_id']} \\")
        lines.append(f"        --ip-a {a['ip_v4']} --ip-b {b['ip_v4']} \\")
        lines.append(f"        --msm-fwd {b['msm_id']} --msm-rev {a['msm_id']} \\")
        lines.append(f"        --start {start} --stop {stop} \\")
        lines.append(f"        --output-dir {output_dir} \\")
        lines.append(f"        --name-fwd {label}-fwd --name-rev {label}-rev")
        lines.append(f'    touch "{done_file}"')
        lines.append(f"    FETCHED=$((FETCHED + 1))")
        lines.append(f"fi")
        lines.append("")

    lines.append(f'echo ""')
    lines.append(f'echo "========================================="')
    lines.append(f'echo "FETCH COMPLETE"')
    lines.append(f'echo "========================================="')
    lines.append(f'echo "Fetched: $FETCHED"')
    lines.append(f'echo "Skipped (already had data): $SKIPPED"')
    lines.append(f'echo "Total pairs: {len(final_pairs)}"')
    lines.append(f'echo ""')
    lines.append(f'echo "Empty files (failed fetches):"')
    lines.append(f'find {output_dir} -name "*.ndjson" -empty -print')

    with open(script_path, "w") as f:
        f.write("\n".join(lines) + "\n")

    Path(script_path).chmod(0o755)
    print(f"Fetch script written to {script_path}")


def main():
    parser = argparse.ArgumentParser(description="Discover RIPE Atlas anchor mesh pairs")
    parser.add_argument("--region", choices=["europe", "all"], default="europe",
                        help="Region filter (default: europe)")
    parser.add_argument("--max-per-cc", type=int, default=1,
                        help="Max pairs per country combination (default: 1)")
    parser.add_argument("--output", default="atlas_schedule/mesh_pairs.json",
                        help="Output JSON path")
    parser.add_argument("--gen-fetch", action="store_true",
                        help="Also generate fetch_final.sh")
    parser.add_argument("--fetch-dir", default="long-term-res/04-06",
                        help="Output dir for fetch script")
    parser.add_argument("--start", default="2026-03-17T00:00:00Z",
                        help="Fetch start time ISO 8601")
    parser.add_argument("--stop", default="2026-03-31T00:00:00Z",
                        help="Fetch stop time ISO 8601")
    args = parser.parse_args()

    # Step 1: Fetch all anchors
    print("Step 1: Fetching all RIPE Atlas anchors...")
    all_anchors = fetch_all_anchors()
    print(f"  Total anchors: {len(all_anchors)}")

    # Filter to active IPv4
    active = [a for a in all_anchors
              if a.get("ip_v4") and not a.get("is_disabled", True)]
    print(f"  Active IPv4 anchors: {len(active)}")

    # Region filter
    if args.region == "europe":
        active = [a for a in active if a.get("country", "") in EUROPEAN_COUNTRIES]
        print(f"  European anchors: {len(active)}")

    # Group by country
    by_country = defaultdict(list)
    for a in active:
        by_country[a.get("country", "??")].append(a)
    print(f"  Countries: {len(by_country)}")
    for cc in sorted(by_country.keys()):
        print(f"    {cc}: {len(by_country[cc])}")

    # Step 2: Find mesh measurements
    print(f"\nStep 2: Discovering mesh measurements for {len(active)} anchors...")
    meshable = []
    failed = []

    for i, a in enumerate(active):
        ip = a["ip_v4"]
        msm_id, participants = find_mesh_measurement_quiet(ip)

        if msm_id:
            meshable.append({
                "probe_id": a["probe"],
                "ip_v4": ip,
                "country": a.get("country", "??"),
                "city": a.get("city", ""),
                "as_v4": a.get("as_v4", ""),
                "fqdn": a.get("fqdn", ""),
                "msm_id": msm_id,
                "participants": participants,
            })
        else:
            failed.append(f"{a.get('country','??')}/{a.get('city','?')} ({ip})")

        if (i + 1) % 25 == 0 or (i + 1) == len(active):
            print(f"  Checked {i+1}/{len(active)}: {len(meshable)} meshable, {len(failed)} failed")

        time.sleep(0.3)

    print(f"\n  Meshable anchors: {len(meshable)}")
    if failed:
        print(f"  Failed ({len(failed)}): {', '.join(failed[:10])}" +
              (f" ... and {len(failed)-10} more" if len(failed) > 10 else ""))

    # Step 3: Select pairs
    print(f"\nStep 3: Selecting pairs (max {args.max_per_cc} per country combination)...")
    pairs = select_pairs(meshable, max_per_cc=args.max_per_cc)
    print(f"  Selected {len(pairs)} pairs")

    # Country pair breakdown
    cc_counts = defaultdict(int)
    cross_country = 0
    same_country = 0
    for p in pairs:
        cc_a = p["anchor_a"]["country"]
        cc_b = p["anchor_b"]["country"]
        cc_counts[tuple(sorted([cc_a, cc_b]))] += 1
        if cc_a == cc_b:
            same_country += 1
        else:
            cross_country += 1

    print(f"  Cross-country: {cross_country}, Same-country: {same_country}")
    print(f"  Unique country pairs: {len(cc_counts)}")

    # Save to JSON
    output = {
        "discovered_at": time.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "region": args.region,
        "n_anchors_total": len(all_anchors),
        "n_active_ipv4": len(active),
        "n_meshable": len(meshable),
        "n_pairs": len(pairs),
        "max_per_cc": args.max_per_cc,
        "meshable_anchors": meshable,
        "pairs": pairs,
    }

    Path(args.output).parent.mkdir(parents=True, exist_ok=True)
    with open(args.output, "w") as f:
        json.dump(output, f, indent=2)
    print(f"\nSaved to {args.output}")

    # Optionally generate fetch script
    if args.gen_fetch:
        script_path = "notebooks/04-06/fetch_final.sh"
        Path(script_path).parent.mkdir(parents=True, exist_ok=True)
        generate_fetch_script(pairs, args.fetch_dir, args.start, args.stop, script_path)

    print(f"\nDone. {len(pairs)} pairs ready for fetching.")


if __name__ == "__main__":
    main()
