# Perturbation design (Stage 2: inhibitory gain)

**The authoritative design, analysis and go/no-go criteria are in [`stage2_preregistration.md`](stage2_preregistration.md)**, locked 2026-12-08 before any perturbation run on the full connectome (git tag `prereg-stage2`). This file explains them in plain language and records how they will be implemented. Where the two differ, the pre-registration wins; a change to it requires a decisions.md entry approved by Adam, and is reported as a deviation.

## What is perturbed
All edges whose **pristine** weight is negative (presynaptic GABA or glutamate under Shiu et al.'s sign rule; 5,886,646 of 14,687,178 edges in v630) are multiplied by a gain k. Excitatory weights are untouched. The mask is always computed from the pristine weights, never from already-scaled ones.

## Doses and trials
- Main grid k ∈ {1, 1.25, 1.5, 2, 3, 4, 6, 8}; 100 trials × 1 s per dose, 100 Hz sugar-GRN stimulus.
- Extension: if mean normalized MN9 at k = 8 is > 0.5, add k = 12 and 16 (no further).
- Refinement: add 3 log-spaced doses strictly between the adjacent pair of doses whose mean normalized MN9 brackets 0.5 (none if no pair brackets it).
- Paired seeds: trial i uses seed_base + i at every dose (Gate 1's seed_base, 20261201). k = 1 trials 0–29 must reproduce Gate 1 exactly.
- 200 Hz: main-grid doses, 30 trials each, exploratory only.

## Readout and analysis
- MN9 rate per trial, zero-filled; normalized to the mean of our k = 1 run (100 trials, same seeds).
- k₅₀ = dose where normalized MN9 = 0.5 (absolute half-max). Model-based: 4-parameter logistic in log k on per-trial values for k ≥ 1 (top ∈ [0.5, 1.5], bottom ∈ [0, 1], slope > 0). Model-free: linear interpolation in log k between the bracketing doses. Paired bootstrap (2,000 resamples of trial indices), percentile 95% CIs. Spearman trend over k ≥ 1, one-sided. No trials excluded.

## Controls
- **Identity (V1):** k = 1 through the perturbation worker is bit-identical to Gate 1 on the shared seeds.
- **Neuron-order permutation (V2):** shuffled neuron ordering (recorded seed), k = 1 and k = 4, 100 trials each; Welch |z| < 3 for MN9.
- **Stimulus intact (V3):** at every dose up to the upper bracketing dose of k₅₀ (or every dose if not bracketed), the sugar-GRN rate matches our own k = 1 rate: |GRN(k) − GRN(1)| < 3 × Welch SE. This replaces any "commanded rate" criterion; the deficit vs the commanded rate (a known 0.1 ms time-step effect, see decisions.md 2026-12-08) is reported for information only.
- **Provenance (V4):** every gate run from a clean, committed tree; raw-spike checksums match; submodule clean.
- **Random-edge (R3):** 10 draws (recorded seeds), each scaling 5,886,646 edges chosen uniformly regardless of sign, at k ∈ {1.5, 2, 3, 4, 6, 8} plus refinement doses, 30 trials per draw per dose.
- **Direction (reported, not gating):** k ∈ {0.5, 0.75}, 100 trials each; a paradoxical decrease in MN9 is flagged and must be explained.

## Implementation requirements (Prompt 02, Phase 1)
- `scale_weights(w_pristine, mask, k)` is pure: returns a new array, never modifies the pristine one (CLAUDE.md rule 6). The pristine array's SHA-256 is logged and must never change.
- The worker reproduces `run_trial`'s steps using Shiu's own functions (`create_model`, `poi`, then run, as in `run_trial`), with a weight-override step after `create_model` and before the run; Shiu's code is not edited.
- Before every override, Brian's `syn.i` / `syn.j` are checked element by element against the parquet pre/post indices; weights are assigned only if they match.
- Each condition logs k, mask name, edges modified, excitatory weight sum (must equal pristine exactly) and inhibitory weight sum (must equal pristine × k to float tolerance).
- Default n_proc = 3 (`config/compute.yaml`).

## Known modeling limitations
Current-based synapses (no reversal potentials, so no shunting inhibition); a single synaptic decay constant (prolonged GABA-A IPSC decay is not represented); EM-predicted transmitter identities and signs; the reset sets g = 0 on every spike, erasing pending inhibition in neurons that fire. See README.
