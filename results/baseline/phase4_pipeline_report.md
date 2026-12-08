# Phase 4 pipeline — Gate 1 PASS

Commit 23a2b00, finished 2026-12-08 05:39, total 2 min.

- Pilot (100 Hz, 5 trials, 1 worker): per-worker peak **3063 MB**; trial 0 rerun identical: True.
- n_proc = min(4, floor(12288 / 3063)) = **4**.
- Full 100 Hz: sugarR_100Hz__8a194ba97f, 1 min, peak 3053 MB, tree clean.
- Full 200 Hz: sugarR_200Hz__b8c9b54094, 1 min, peak 3054 MB, tree clean.
- Brian cache: before 11294 files / 432.6 MB, after 11336 files / 434.2 MB.

Details: `results/baseline/gate1_report.md`, `results/baseline/gate1_summary.csv`, `results/baseline/gate1_mn9_per_trial.png`.
