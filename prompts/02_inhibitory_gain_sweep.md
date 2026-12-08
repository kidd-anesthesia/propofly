# Prompt 02 — Inhibitory-gain sweep, controls, fit, go/no-go

**Read `CLAUDE.md` first. Its rules override anything here.**
Prerequisite: Gate 1 PASS is tagged (`gate1-pass`), and the Gate 1 housekeeping is committed and pushed with a clean tree.
Do ONE phase at a time and end each with the STOP report template from Prompt 01. Phase 2 is the exception: it is one detached pipeline that runs to the go/no-go report and then stops.

## Goal
Answer one question with criteria fixed before any data exists: **does scaling up inhibitory synaptic weights reduce MN9 firing in a dose-dependent, inhibition-specific way, with the stimulus intact?** Then give a GO / NO-GO verdict for the ASA abstract.

## Non-goals
- No other mechanisms (excitatory, leak, NMDA-like), no washout, no v783, no Flappy/meme demos.
- No changes to model parameters, the Gate 1 runner's behavior at k = 1, or Shiu's code.
- No new criteria, doses, or analyses after Phase 0 except through the pre-specified rules below. If something unplanned seems necessary, STOP and ask.

---

## Phase 0 — Pre-register (documents only, no perturbation runs)
1. Write `docs/stage2_preregistration.md` containing **exactly** the design, analysis, and go/no-go criteria in the sections "Design", "Analysis" and "Go/no-go criteria" below. Copy them verbatim, then add the current commit hash and date.
2. Update `docs/perturbation_design.md` and the README "Perturbation design" section to match it. Keep README "pre-results" language.
3. Add a decisions.md entry: "Stage 2 criteria locked before any perturbation run on the full connectome."
4. Commit, create the tag `prereg-stage2`, and push the commit **and the tag**. The public tag timestamp is the evidence of pre-specification.
**STOP.** Report the tag, the commit hash, and a link to the file on GitHub.

## Phase 1 — Perturbation code and tripwires (no sweeps)
Build `src/propofly/perturb.py` and the trial-worker hook. Shiu's `run_trial` builds the network and runs it in one function, so our worker must reproduce its steps (Shiu's `create_model`, then Poisson input, then run) with a weight-override step in between. Use Shiu's functions; don't copy and edit them.

Required behavior:
- `scale_weights(w_pristine, mask, k) -> np.ndarray` is pure: it returns a **new** array and never modifies `w_pristine`. The mask is computed from the **pristine** weights (`w_pristine < 0`), never from already-scaled weights.
- **Synapse-order check before every override:** read back Brian's `syn.i` and `syn.j` and assert they equal the parquet presynaptic and postsynaptic indices, element by element. Assign weights only after this passes. (Brian's internal synapse order is not guaranteed to match row order. A mismatch would scale the wrong synapses with no error.)
- Every condition logs: k, mask name, number of edges modified, sum of excitatory weights (must equal pristine exactly), sum of inhibitory weights (must equal pristine × k to float tolerance), and a SHA-256 of the pristine array (must never change).

Tests (`tests/test_perturb.py`), all on toy networks or the loaded arrays, with no full-brain sweep:
1. **Purity:** the pristine checksum is unchanged after a condition sequence of k = 1, 2, 4, 2, 1.
2. **No compounding:** that sequence yields arrays identical to scaling fresh each time; the last k = 1 equals pristine bit for bit.
3. **Counts:** the inhibitory mask on v630 modifies exactly 5,886,646 edges; the excitatory sum is unchanged to the integer (in synapse-count units).
4. **Synapse order:** on a toy network built through the same code path, deliberately permute the edge table, then confirm the order check fails loudly.
5. **Known-answer toy network:** one Poisson-driven excitatory neuron and one inhibitory neuron, both projecting onto a target. The target's rate must decrease monotonically with k, and k = 1 must match the unperturbed toy run exactly.
6. **Random-edge mask:** a draw selects exactly 5,886,646 edges, uniformly regardless of sign, from a recorded seed. The same seed gives the same draw, and different seeds give different draws.
7. **Neuron-order permutation helper:** shuffle the neuron table's row order, remap all indices, and confirm on the loaded arrays that every (pre ID, post ID, weight) triple is preserved.

Full-brain **identity check** (the only full-brain run in this phase): k = 1 through the new worker, 100 Hz, trials 0–4, with Gate 1 seeds. The spikes must be **bit-identical** to the Gate 1 raw spikes for those trials. Also measure peak memory per worker with the override step in place.
**STOP.** Report the test results, the identity check, the memory per worker, and the n_proc you plan to use (default 3).

## Phase 2 — One detached pipeline: sweep → controls → evaluation → STOP
Run from a clean tree at a committed hash, detached (caffeinate, nohup, own session), with per-trial saves and a log. Stages, in this order:
1. **Smoke test** (exploratory, labeled as such): k ∈ {1, 4, 8} × 10 trials. Confirm the pipeline runs end to end. These results can't change any criterion.
2. **Main sweep** (gate run): every dose in the Design below, 100 trials each, paired seeds.
3. **Refinement** (gate run): apply the pre-specified refinement rule, then run the extra doses.
4. **Controls** (gate runs): random-edge, permutation, direction.
5. **Exploratory 200 Hz sweep:** main-grid doses, 30 trials each, labeled exploratory.
6. **Evaluation:** compute every criterion mechanically and write `results/stage2/stage2_report.md` with the verdict.
If any stage errors, stop the pipeline and write what failed. Do not retry with altered settings.
**STOP after the report.**

## Phase 3 — Figures and write-up (only after Adam approves the verdict)
Dose–response figure: raw per-dose means ± 95% CI, the fitted curve, k₅₀ with CI, the random-edge envelope and the direction-control points. Stimulus-delivery figure: GRN rate vs k. Update the README with the result table, figure, and verdict, keeping the language exactly as strong as the criteria allow. Commit and push. Prepare `v0.2.0` release notes, but don't publish them.

---

## Design (copy verbatim into the pre-registration)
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

## Analysis (copy verbatim)
- **Primary estimand, k₅₀:** the dose at which normalized MN9 equals **0.5 of baseline** (an absolute half-max, not the midpoint of a fitted curve's top and bottom).
- **Model-based estimate:** 4-parameter logistic in log k, fitted to per-trial normalized rates for k ≥ 1. Bounds: top ∈ [0.5, 1.5], bottom ∈ [0, 1], Hill slope > 0. k₅₀ is read from the fitted curve where it crosses 0.5. If the curve doesn't cross 0.5 within the tested range, k₅₀ is "not bracketed".
- **Model-free estimate:** linear interpolation in log k between the two bracketing doses' mean normalized MN9.
- **Uncertainty:** paired bootstrap, 2,000 resamples of trial indices (the same indices at every dose), refitting each time. Report percentile 95% CIs for both estimates. If the 4PL fails to converge on the original data, use the model-free estimate as primary and say so.
- **Trend:** Spearman correlation between log k and per-trial normalized MN9 over k ≥ 1, one-sided (negative).
- All per-dose summaries are reported as mean, SD, n, and 95% CI. No trials are excluded.

## Go/no-go criteria (copy verbatim)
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

---

## Phase 2 report template (in addition to the standard STOP template)
```
VERDICT: GO / NO-GO (informative) / NO-GO (broken)
V1 … V4: PASS/FAIL with numbers
R1: normalized MN9 at highest dose = …, Spearman ρ = …, p = …
R2: k₅₀ (4PL) = … [95% CI …–…], ratio = …; k₅₀ (model-free) = …
R3: inhibitory = … vs random draws (min … / mean … / max …), z = …
Extension triggered? Refinement doses added: …
Direction control: k=0.5 → …, k=0.75 → …
Exploratory 200 Hz: one-line summary
Compute: trials run, wall time, peak memory per worker, Brian cache size
```
