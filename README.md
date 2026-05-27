# Modelling Internet Round-Trip Time Distributions from Traceroute Data

MEng Computer Science Final Year Project. Models per-path RTT
distributions for IP pairs from RIPE Atlas traceroute data, using a
Lognormal + Generalised Pareto (GPD) splice fitted per stable
base-delay regime. This repository holds the code and notebooks; the
report PDF is submitted separately.

## Repository layout

```
process/                  Canonical pipeline modules (parsing, regime detection, comparison).
simulators/               LN+GPD splice fitter and the LinkSimulator export format.
atlas_schedule/           RIPE Atlas API helpers (scheduling, fetching, mesh discovery).
notebooks/
  primary/                Notebooks that produced the report's results (numbered in report order).
  secondary/              Exploratory and dead-end notebooks, kept for completeness.
long-term-res/            Raw measurement data per campaign date (MM-DD).
controlled-attempts/      Earliest exploratory campaigns (used by some secondary notebooks).
models/                   A few exported LinkSimulator JSON models from active campaigns.
```

## Notebooks → report sections

`primary/` is ordered to match the report's narrative flow:

| Notebook directory | Backs report section |
|---|---|
| `01-active-case-studies/` | §6.1 Cases 1, 2; §7.3 link-level dead-end |
| `02-active-case-3-temporal/` | §6.1 Case 3 (Porto Alegre ↔ Ponta Grossa, three campaigns); §3.3.1 IQR figure |
| `03-mixture-and-splice/` | §4.3.2 mixture overfit; §4.3.3 LN+GPD splice intro |
| `04-bulk-distribution/` | Validates lognormal bulk choice (§4.3.3, §7.4 "Known Dead Ends") |
| `05-active-vs-passive/` | §6.2 active vs passive comparison |
| `06-regime-detection/` | §4.4 PELT regime detection and boundary refinement |
| `07-intermediate-scale/` | §6.3 opener (15-pair intermediate validation) |
| `08-final-validation/` | §6.3, §6.4 large-scale validation across 518 pairs |
| `09-supplementary/` | Head-to-head LN+GPD vs Lognormal vs Weibull comparison across all 965 final-validation datasets. See [`09-supplementary/README.md`](notebooks/primary/09-supplementary/README.md). |

`secondary/` holds:

- `early-pittsburgh-sacramento/`, `early-active-campaigns/` — earliest exploratory campaigns.
- `anchor-feasibility/` — pre-passive feasibility check.
- `validation-prep/` — data preparation for the active-vs-passive comparison.
- `per-hop-investigation/` — link-level dead end (referenced in §7.3).
- `scale-iteration/` — pre-final iteration, superseded by `08-final-validation/`.

## Setup

Python 3.13. From the project root:

```
python -m venv .venv
source .venv/bin/activate
pip install numpy scipy pandas matplotlib seaborn ruptures joblib \
            ripe.atlas.sagan ripe.atlas.cousteau requests python-dotenv
```

For the RIPE Atlas API helpers in `atlas_schedule/`, copy
`atlas_schedule/.env.example` to `atlas_schedule/.env` and fill in
your own RIPE Atlas API key and account email. None of the analysis
notebooks need this — only `schedule_measurements.py` and
`fetch_*.py` do.

## Data

Raw traceroute data lives in `long-term-res/<MM-DD>/` as one or two
ndjson files per campaign (typically `fwd.ndjson` and `rev.ndjson`,
or `<label>-fwd.ndjson` / `<label>-rev.ndjson` for the anchor mesh).

The headline 14-day passive dataset used by `08-final-validation/`
(518 pairs across 31 European countries, ~4.3 GB raw) is **not
included** in this submission. To regenerate it:

```
python atlas_schedule/discover_mesh_pairs.py \
    --region europe --max-per-cc 1 \
    --output atlas_schedule/mesh_pairs.json
python atlas_schedule/fetch_parallel.py --workers 8 \
    --pairs-file atlas_schedule/mesh_pairs.json \
    --output-dir long-term-res/04-06 \
    --start 2026-03-20T00:00:00Z \
    --stop  2026-04-03T00:00:00Z
```

Discovery takes about 10 minutes (one API call per anchor); the
parallel fetch takes a few hours.

## Running the canonical pipeline

The end-to-end flow used by `08-final-validation/final_validation.ipynb`:

```python
from process.data_pipeline import load_dataset
from process.regime_detection import detect_all_regimes, segment_path_by_regime
from process.comparison_utils import temporal_validate

# 1. Load + clean + simplify + compute jitter (6h windows for passive data)
df_fwd, df_rev = load_dataset("long-term-res/04-06/fr-de-fwd.ndjson",
                              "long-term-res/04-06/fr-de-rev.ndjson",
                              name="FR-DE", window_hours=6)

# 2. Detect base-delay regimes per path
regimes = detect_all_regimes(df_fwd)

# 3. For each path-regime: clean and fit
for path, result in regimes.items():
    for regime in result["regimes"]:
        seg = segment_path_by_regime(df_fwd, path, regime)
        if seg is None:
            continue
        # 4. Fit LN+GPD splice on chronological train/test split
        out = temporal_validate(seg["jitter"].values, seg["burst_window"].values)
        # out has the fitted model, KS p-values, Wasserstein distance, etc.
```

Active campaigns (UDP Paris traceroute, 16 flow IDs, 1-minute bursts)
use `window_hours=1`; passive anchor mesh data (ICMP, 15-min
intervals) uses `window_hours=6`. See §3.3.2 of the report for the
window-size choice.

## Notes

- Notebooks contain hardcoded `/Users/george/uni/fyp/...` paths in
  some `sys.path` and data-loading cells. They are kept as-is to
  document which dataset each notebook used; adjust to your own
  location if re-running.
- Large output cells (embedded plots) are preserved in the
  notebooks so results can be inspected without re-running.
- `models/` contains a few exported LinkSimulator JSON models from
  early active campaigns. The full-scale fitted models are produced
  by `08-final-validation/` at runtime and not committed.
