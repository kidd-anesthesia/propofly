# Stage 2 pre-registration: inhibitory-gain sweep (Propofly)

**Locked before any perturbation run on the full connectome.**
Date: 2026-12-08. Written at commit `9a1de80cb7d679b9d0dfbf1f052843fde308dee8` (Gate 1 passed, tag `gate1-pass`); this file is in the commit tagged `prereg-stage2`.
Source: `prompts/02_inhibitory_gain_sweep.md`. The three sections below are copied from it verbatim (only the "(copy verbatim …)" notes were removed from the headings).

Question: does scaling up inhibitory synaptic weights reduce MN9 firing in a dose-dependent, inhibition-specific way, with the stimulus intact?

## Design
- **Model:** Shiu et al. 2024 LIF, FlyWire v630, parameters unchanged, pinned submodule 91bdd1e.
- **Stimulus:** the 21 right sugar GRNs, Poisson at 100 Hz (primary). 200 Hz is exploratory only.
- **Readout:** MN9 (720575940660219265) firing rate per 1 s trial, zero-filled.
- **Perturbation (inhibitory gain):** wᵢⱼ → k·wᵢⱼ for all edges with pristine wᵢⱼ < 0 (presynaptic GABA or glutamate per the reference sign rule). Excitatory weights unchanged.
- **Main dose grid:** k ∈ {1, 1.25, 1.5, 2, 3, 4, 6, 8}.
- **Extension rule:** if mean normalized MN9 at k = 8 is > 0.5, also run k ∈ {12, 16}. No further extension; the highest dose is then 16.
- **Refinement rule:** after the main sweep (plus extension if triggered), identify the adjacent pair of doses whose mean normalized MN9 brackets 0.5, and add 3 log-spaced doses strictly between them. If no pair brackets 0.5, add no refinement doses.
- **Trials:** 100 per dose. Trial i uses the same seed at every dose (paired seeds; trial i's seed = seed_base + i, with Gate 1's seed_base). Trials 0–29 at k = 1 must reproduce the Gate 1 run exactly.
- **Normalization:** normalized MN9(k) = per-trial rate ÷ mean rate at k = 1 (100 trials, same seeds).
- **Controls:**
  - *Identity:* k = 1 via the perturbation worker is bit-identical to Gate 1 (Phase 1 check).
  - *Direction (disinhibition):* k ∈ {0.5, 0.75}, 100 trials each.
  - *Random-edge:* 10 independent draws (recorded seeds), each scaling 5,886,646 edges chosen uniformly regardless of sign. Run at k ∈ {1.5, 2, 3, 4, 6, 8} (plus the refinement doses if any), 30 trials per draw per dose.
  - *Neuron-order permutation:* a shuffled neuron ordering (recorded seed), run at k = 1 and k = 4, 100 trials each.
  - *Stimulus delivery:* GRN rate recorded in every condition.

## Analysis
- **Primary estimand, k₅₀:** the dose at which normalized MN9 equals **0.5 of baseline** (an absolute half-max, not the midpoint of a fitted curve's top and bottom).
- **Model-based estimate:** 4-parameter logistic in log k, fitted to per-trial normalized rates for k ≥ 1. Bounds: top ∈ [0.5, 1.5], bottom ∈ [0, 1], Hill slope > 0. k₅₀ is read from the fitted curve where it crosses 0.5. If the curve doesn't cross 0.5 within the tested range, k₅₀ is "not bracketed".
- **Model-free estimate:** linear interpolation in log k between the two bracketing doses' mean normalized MN9.
- **Uncertainty:** paired bootstrap, 2,000 resamples of trial indices (the same indices at every dose), refitting each time. Report percentile 95% CIs for both estimates. If the 4PL fails to converge on the original data, use the model-free estimate as primary and say so.
- **Trend:** Spearman correlation between log k and per-trial normalized MN9 over k ≥ 1, one-sided (negative).
- All per-dose summaries are reported as mean, SD, n, and 95% CI. No trials are excluded.

## Go/no-go criteria
**Validity checks (failure of any → NO-GO (broken): debug, don't interpret):**
- V1. Identity: k = 1 via the perturbation worker is bit-identical to Gate 1 on the shared seeds, and all tests pass.
- V2. Permutation invariance: shuffled vs original ordering at k = 1 and at k = 4, |z| < 3 (Welch) for MN9.
- V3. Stimulus intact: at every dose ≤ the upper bracketing dose of k₅₀ (or every dose, if not bracketed), |GRN rate(k) − GRN rate(1)| < 3 × SE of the difference (Welch). Failures at higher doses are reported but not fatal.
- V4. Provenance: every gate run comes from a clean tree, raw-spike checksums match, and the submodule is clean.

**Result criteria (all required for GO):**
- R1. Dose-dependence: mean normalized MN9 at the highest dose run is ≤ 0.5, AND Spearman ρ < 0 with one-sided p < 0.01.
- R2. Bracketed and precise: model-based k₅₀ lies within the tested range; its 95% CI upper/lower ratio is < 2; and the model-free k₅₀ falls inside the model-based 95% CI.
- R3. Specificity: at the main-grid dose nearest k₅₀, the inhibitory condition's mean normalized MN9 is below the mean of **every one** of the 10 random-edge draws, AND below the mean across the draws by more than 3 × the SE of that difference.

**Reported, not gating:** direction control (expected: k < 1 does not decrease MN9; a paradoxical decrease is flagged and must be explained in the write-up); the exploratory 200 Hz sweep; GRN deficit vs commanded rate.

**Verdict:**
- **GO:** V1–V4 and R1–R3 all pass.
- **NO-GO (informative):** V1–V4 pass, but any of R1–R3 fails. This is a real negative result; report which criterion failed and by how much.
- **NO-GO (broken):** any of V1–V4 fails. Don't interpret any result criteria.
