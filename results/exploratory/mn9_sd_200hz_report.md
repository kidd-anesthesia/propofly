# EXPLORATORY — MN9 trial-to-trial SD at 200 Hz (not a gate run)

100 new trials at 200 Hz (seeds 20261501..20261600, not used before), v630, 1 s each, n_proc 3. Report only; nothing was changed based on it.

| set | n | mean MN9 (Hz) | SD ddof=0 | SD ddof=1 | 95% CI of SD |
|---|---|---|---|---|---|
| Shiu reference | 30 | 93.27 | 3.15 | 3.20 | 2.55–4.31 |
| ours, Gate 1 run | 30 | 93.30 | 4.92 | 5.00 | 3.99–6.73 |
| ours, 100 new trials | 100 | 92.73 | 5.18 | 5.20 | 4.57–6.04 |
| ours, all 130 | 130 | 92.86 | 5.12 | 5.14 | 4.59–5.86 |

Same spread? (variance ratio ours/reference; two-sided p; F assumes normality, Brown-Forsythe is robust)

| comparison | variance ratio | p (F) | p (Brown-Forsythe) |
|---|---|---|---|
| Gate 1 30 vs reference | 2.44 | 0.0192 | 0.0631 |
| new 100 vs reference | 2.64 | 0.00394 | 0.00867 |
| all 130 vs reference | 2.58 | 0.00419 | 0.0107 |
| new 100 vs our Gate 1 30 | 1.08 | 0.84 | 0.628 |

**Does the gap persist?** Yes: new 100 trials SD 5.20 Hz vs reference 3.20 Hz (Brown-Forsythe p = 0.00867). Caveat: the reference has only 30 trials, so its SD is itself uncertain (see its CI).
