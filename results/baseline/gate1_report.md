# Gate 1: baseline reproduction — PASS

Our v630 runs (30 trials × 1000 ms, seeds 20261201+i) vs Shiu's shipped outputs. Pass rule: |ours − reference| < 3 × Welch SE (ddof=1).

## 100 Hz sugar GRN input

| | ours | reference | diff | SE | z | pass |
|---|---|---|---|---|---|---|
| MN9 (Hz) | 68.57 ± 5.28 SD | 67.03 ± 6.60 SD | +1.53 | 1.57 | +0.98 | yes |
| sugar GRN mean (Hz) | 99.08 | 98.98 | +0.10 | 0.48 | +0.20 | yes |

GRN deficit vs commanded (information only): ours 0.92%, reference 1.02%.

## 200 Hz sugar GRN input

| | ours | reference | diff | SE | z | pass |
|---|---|---|---|---|---|---|
| MN9 (Hz) | 93.30 ± 4.92 SD | 93.27 ± 3.15 SD | +0.03 | 1.08 | +0.03 | yes |
| sugar GRN mean (Hz) | 196.63 | 196.75 | -0.12 | 0.60 | -0.20 | yes |

GRN deficit vs commanded (information only): ours 1.68%, reference 1.62%.

## All criteria

| rate | criterion | pass | ours | reference | detail |
|---|---|---|---|---|---|
| 100 | MN9 Welch |diff| < 3 SE | True | 68.567 | 67.033 | diff +1.533 Hz, SE 1.569, z +0.98 |
| 100 | sugar GRN Welch |diff| < 3 SE | True | 99.078 | 98.983 | diff +0.095 Hz, SE 0.479, z +0.20 |
| 100 | MN9 trial SD > 0 | True | 5.283 | 6.595 | population SD (ddof=0) |
| 100 | run is a clean-tree gate run | True | clean |  | sugarR_100Hz__8a194ba97f.provenance.json, commit 23a2b00 |
| 100 | raw spikes match recorded sha256 | True | 292374 |  | results/raw/sugarR_100Hz__8a194ba97f.parquet |
| 100 | submodule clean during run | True | 91bdd1e |  |  |
| 100 | INFO: GRN deficit vs commanded (%) |  | 0.922 | 1.017 | information only, not a criterion |
| 200 | MN9 Welch |diff| < 3 SE | True | 93.3 | 93.267 | diff +0.033 Hz, SE 1.085, z +0.03 |
| 200 | sugar GRN Welch |diff| < 3 SE | True | 196.633 | 196.754 | diff -0.121 Hz, SE 0.604, z -0.20 |
| 200 | MN9 trial SD > 0 | True | 4.92 | 3.151 | population SD (ddof=0) |
| 200 | run is a clean-tree gate run | True | clean |  | sugarR_200Hz__b8c9b54094.provenance.json, commit 23a2b00 |
| 200 | raw spikes match recorded sha256 | True | 508644 |  | results/raw/sugarR_200Hz__b8c9b54094.parquet |
| 200 | submodule clean during run | True | 91bdd1e |  |  |
| 200 | INFO: GRN deficit vs commanded (%) |  | 1.683 | 1.623 | information only, not a criterion |
|  | submodule clean now | True |  |  | git -C external/Drosophila_brain_model status --porcelain |
