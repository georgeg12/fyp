# 09 — Supplementary results

## [model-comparison-at-scale/](model-comparison-at-scale/)

Head-to-head comparison of the **LN+GPD splice** model against the
simpler **plain lognormal** and **two-parameter Weibull** baselines,
across all the final-validation datasets. The report's §6.3 reports
LN+GPD pass rates in isolation, and this directory adds cross-model
comparison.

All three models are fitted on the same chronological 75/25 train/test
split as `08-final-validation/final_validation.ipynb`.

- `model_comparison_full.csv` — 2,982 rows (994 datasets × 3 models),
  one row per (dataset, model) pair with AIC, KS train p, KS test p,
  and Wasserstein distance between synthetic and held-out test samples.
  The LN+GPD rows are identical to
  `08-final-validation/validation_results.csv`.
- `summary.ipynb` — pass-rate / Wasserstein / AIC summary tables and
  two figures (`passrates_by_class.png`, `wasserstein_cdf_by_model.png`).
- `run_comparison.py` — driver script. ~5 minutes on 8 cores using the
  cached `long-term-res/04-06/.all_dfs.pkl` (regenerate with
  `08-final-validation/final_validation.ipynb` if missing).

Headline pass rates:

| Model     | Fitted | Train KS pass | Test KS pass | Median W (ms) | W < 1% base delay | AIC wins (of 958) |
|-----------|-------:|--------------:|-------------:|--------------:|------------------:|------------------:|
| Lognormal |    994 |   462 (46.5%) |  299 (30.1%) |        0.0662 |        821 (82.6%) |      245 (25.6%) |
| Weibull   |    994 |   157 (15.8%) |  179 (18.0%) |        0.0789 |        800 (80.5%) |       60 (6.3%)  |
| LN+GPD    |    965 |   555 (57.5%) |  308 (31.9%) |        0.0681 |        793 (82.2%) |      653 (68.2%) |

LN+GPD wins AIC and KS comfortably. At the practical adequacy threshold
(Wasserstein < 1% of base delay) all three models perform within a
couple of percentage points.

**Why LN+GPD has 965 rows while Lognormal and Weibull have 994.** The
splice requires at least 30 tail exceedances above the candidate
threshold `u` for the GPD piece to be estimable. The 29 datasets where
LN+GPD does not fit are all small one-many secondary paths with
`N_train` between 84 and 119 (median 109). In this case the tail slice
has fewer than 30 points at every threshold in `P75–P95`, so the grid
search aborts. Lognormal and Weibull fit the distribution as one piece,
with no tail-region requirement, so they cover these small datasets too.
