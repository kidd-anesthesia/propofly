# Prompt 01 — Scaffold, verify data, reproduce Shiu's baseline

**Read `CLAUDE.md` first. Its rules override anything here.**
Do ONE phase at a time. End each phase with the STOP report (template at bottom) and wait for Adam's approval.

## Context
We are adding anesthetic-like perturbations to the Shiu et al. 2024 (Nature, doi:10.1038/s41586-024-07763-9) leaky integrate-and-fire model of the Drosophila brain. Before perturbing anything, we must show that we reproduce the published sugar → MN9 result. If the baseline doesn't reproduce, nothing downstream counts.

## Goal of this prompt
A repo where (a) the reference model is pinned and untouched, (b) the connectome data is verified, (c) our readout code is verified against Shiu's shipped outputs, and (d) we have independently reproduced the MN9 baseline on v630.

## Non-goals (do NOT do these)
- No perturbation code, not even a stub with logic. `perturb.py` stays an empty module with a docstring.
- No v783 runs. No plotting beyond a simple sanity figure in Phase 4.
- No changes to model parameters. No "fixes" to Shiu's code.

---

## Phase 0 — Read and restate (no code, no installs)
1. Read: `CLAUDE.md`, `README.md`, `SETUP_GUIDE.md`, and, after Phase 1 adds the submodule (or by browsing GitHub now), `model.py`, `utils.py` and `example.ipynb` from https://github.com/philshiu/Drosophila_brain_model at commit `91bdd1e`.
2. Report in plain language, at most 15 lines:
   - How a stimulus is delivered (PoissonInput onto `v`, weight = w_syn × f_poi, refractory set to 0 for stimulated neurons).
   - How weights are built (`Excitatory x Connectivity` × w_syn) and where the sign comes from.
   - How rates are computed and **which neurons are missing from the rate table**.
   - Anything in README.md, SETUP_GUIDE.md or CLAUDE.md that contradicts the code.
**STOP.**

## Phase 1 — Scaffold, environment, submodule
1. Create the directory structure in SETUP_GUIDE.md §1. Empty modules get docstrings only.
2. `git submodule add https://github.com/philshiu/Drosophila_brain_model external/Drosophila_brain_model`, then check out `91bdd1e` and record it.
3. `environment.yml`: start from Shiu's `environment.yml` (python 3.10, brian2 2.5.1, numpy 1.24) and add pytest, pyyaml, scipy, matplotlib. **If the pinned brian2/python can't be installed on this Mac (Apple Silicon), STOP and report the options. Do not silently upgrade.**
4. Create the env. Verify that Brian 2's Cython code generation actually works by running a 10-neuron toy network with `prefs.codegen.target = 'cython'` and confirming it doesn't fall back to numpy. Report the compiler found.
5. `config/neurons.yaml`: the 21 sugar GRN root IDs and MN9, keyed by connectome version (v630 only for now), **as strings**. Copy them from Shiu's `example.ipynb` and diff them against it programmatically.
6. `config/baseline.yaml`: connectome `v630`, `r_poi_hz` = [100, 200], `n_run` = 30, `t_run_ms` = 1000, `seed_base` = 20261201. Every value is explicit.
**STOP.** Report the versions installed, the compiler, the submodule commit, and the file tree.

## Phase 2 — Data integrity (no simulation)
1. `src/propofly/ids.py`: build the root ID ↔ index maps from the completeness CSV (row order = Brian index). Unknown IDs raise `KeyError` and print the offending ID.
2. `src/propofly/data.py`: a loader that asserts int64 dtypes and returns the neuron table plus edge arrays.
3. `scripts/verify_data.py` and `tests/test_data_integrity.py` assert, for v630:
   - 127,400 neurons; 14,687,178 edges; 5,886,646 negative and 8,800,532 positive weights; 0 zero weights
   - sum of positive weights = 31,462,331; sum of negative weights = −21,331,308
   - `Presynaptic_ID == ids[Presynaptic_Index]` for 100% of edges (same for post)
   - no presynaptic neuron has mixed-sign outputs
   - all 21 sugar IDs and MN9 present
4. `tests/test_ids.py`:
   - an ID cast to float and back no longer maps to the same neuron (documents the hazard)
   - missing IDs raise and are never silently dropped
   - YAML IDs load as int64
**STOP.** Report the test results. If any number differs from above, report it and don't adjust the test to match.

## Phase 3 — Readout verified against Shiu's shipped outputs (no simulation)
1. `src/propofly/readout.py`: `per_trial_rate(spikes_df, flywire_id, n_run, t_run_s) -> np.ndarray` of length `n_run`, zero-filled. Also `summary(...)` → mean, SD, n.
2. `scripts/check_golden.py`: using the shipped `results/example/sugarR_100Hz.parquet` and `sugarR.parquet`, compute:
   - MN9: expect 67.0 ± 6.6 Hz (100 Hz file) and 93.3 ± 3.2 Hz (200 Hz file); SD is population SD (ddof=0) across 30 trials
   - mean sugar GRN rate: expect ≈ 99 Hz and ≈ 197 Hz. This proves the 200 Hz file was **not** made at the code's 150 Hz default.
3. `tests/test_readout.py`:
   - golden numbers above, to 0.1 Hz
   - a synthetic spike table where MN9 never fires → returns an array of zeros, not empty/NaN/KeyError
   - a synthetic table where MN9 fires in only some trials → missing trials are 0
**STOP.** Report the golden numbers.

## Phase 4 — Reproduce the baseline (Gate 1)
1. `src/propofly/run.py`: a thin wrapper around Shiu's `run_exp`:
   - deep-copies `default_params`; sets `r_poi`, `n_run`, `t_run` explicitly from config
   - experiment name = `f"{label}__{param_hash[:10]}"`, where the hash covers every param, the connectome version and the submodule commit
   - seeds each trial explicitly (`seed_base + trial_index`) **if** that can be done without editing Shiu's code. If it can't, report how Shiu's code currently seeds and propose an option. Don't patch the submodule.
   - writes `results/baseline/<exp>.provenance.json` (see CLAUDE.md rule 9) and keeps spike parquet in `results/raw/`
2. **Pilot:** 100 Hz, `n_run = 5`, `n_proc = 1`. Report wall time and peak memory per worker, then recommend `n_proc` for this Mac given its RAM.
3. **Full:** v630 at 100 Hz and 200 Hz, `n_run = 30`.
4. Compare with Phase 3's golden numbers:
   - Pass if |our mean − reference mean| < 3 × SE of the difference (Welch), for MN9 at both rates
   - AND the sugar GRN rate matches the reference: |our mean − reference mean| < 3 × SE of the difference (Welch, on per-trial means over the 21 GRNs), the same test as MN9. The deficit vs the commanded rate is reported for information only. *(Changed 2026-12-07, before any Phase 4 data existed; was "within ±3% of the commanded rate". See docs/decisions.md.)*
   - AND trial-to-trial SD of MN9 > 0 (seeds really differ)
   - AND the submodule is still clean (`git -C external/Drosophila_brain_model status --porcelain` is empty)
5. Write `results/baseline/gate1_summary.csv` and one simple figure: MN9 rate per trial, ours vs reference, at both rates.
6. Append a dated entry to `docs/decisions.md` with the pass/fail of every criterion.
**STOP — Gate 1.** Do not start any perturbation work. If anything fails, report it and propose hypotheses ranked by likelihood. Don't change parameters.

---

## STOP report template (use exactly this)
```
PHASE: <n> — <name>
DONE: <what was built/run, one line each>
CHECKS: <each check → PASS/FAIL with the actual number>
SURPRISES: <anything unexpected, or "none">
RISKS I'M NOT SURE ABOUT: <or "none">
FILES CHANGED: <list>
NEXT (awaiting approval): <proposed next phase>
```

## Definition of done for Prompt 01
Gate 1 PASS is recorded in `docs/decisions.md`, all tests are green, the submodule is untouched, provenance JSON exists for both full runs, and a local commit is tagged `gate1-pass`. Push only when Adam approves.
