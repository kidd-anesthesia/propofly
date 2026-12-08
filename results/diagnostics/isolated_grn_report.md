# Diagnostic: sugar GRNs simulated in isolation

Generated 2026-12-07 22:26 by `scripts/diag_isolated_grn.py`. Report only; nothing was changed.

**Setup.** The 21 right-hemisphere sugar GRNs, built with Shiu's neuron equations, threshold, reset and refractoriness, driven by Shiu's own `poi()` Poisson input (N = 1, weight w_syn × f_poi = 68.75 mV, refractory 0 ms), with **no synapses**. dt = 0.1 ms. Seeds: 20261301+i (30 requested trials), 20261401+i (100 extra trials).

**Theory.** Brian's PoissonInput with N = 1 delivers at most one event per time step, after the threshold check and before the reset. An event lifts v above threshold; the spike is emitted on the next step, and an event arriving in that same step is erased by the reset. One dead step per spike gives an output rate r/(1 + r·dt).

### 100 Hz commanded

| | GRN rate (Hz) | deficit vs commanded |
|---|---|---|
| Theory: one dead 0.1 ms step per spike | 99.01 | 0.99% |
| Isolated, 30 trials (requested) | 99.35 ± 0.34 SE | 0.65% |
| Isolated, 100 extra trials (precision) | 99.14 ± 0.21 SE | 0.86% |
| Shiu full-brain reference, 30 trials | 98.98 | 1.02% |

- Precision run vs theory: +0.64 SE.
- Isolated (30) − full-brain reference: +0.37 Hz, SE 0.49, z = +0.75 → no detectable difference.
- Isolated (all 130) − full-brain reference: +0.21 Hz, SE 0.40, z = +0.53 → no detectable difference.

### 200 Hz commanded

| | GRN rate (Hz) | deficit vs commanded |
|---|---|---|
| Theory: one dead 0.1 ms step per spike | 196.08 | 1.96% |
| Isolated, 30 trials (requested) | 196.70 ± 0.49 SE | 1.65% |
| Isolated, 100 extra trials (precision) | 196.31 ± 0.27 SE | 1.85% |
| Shiu full-brain reference, 30 trials | 196.75 | 1.62% |

- Precision run vs theory: +0.85 SE.
- Isolated (30) − full-brain reference: -0.06 Hz, SE 0.69, z = -0.08 → no detectable difference.
- Isolated (all 130) − full-brain reference: -0.36 Hz, SE 0.54, z = -0.66 → no detectable difference.

## Verdict

At both rates the isolated deficit is statistically indistinguishable from the full-brain reference deficit, so the reference's shortfall vs the commanded rate is explained by the 0.1 ms time step (input lost during the spike/reset step), not by network inhibition. Caveat: 'indistinguishable' is limited by the reference's 30 trials (SE ≈ 0.4–0.5 Hz); a network effect smaller than ~1.5 Hz could not be ruled out here.

Our own full-brain runs (Phase 4) have not been done yet; this compares with Shiu's shipped reference.

