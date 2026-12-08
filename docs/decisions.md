# Decision log

Dated, append-only. Every gate result, parameter choice, and deviation from plan goes here.

## 2026-12-01 — Initial design
- Baseline reproduced on FlyWire v630 (version used in Shiu et al. 2024); v783 deferred to a later replication.
- Primary stimulus 100 Hz (MN9 unsaturated); 200 Hz secondary check.
- Minimal mechanism named "inhibitory gain" (GABA + glutamate per reference sign rule), not "GABA-A".
- Reference model used unmodified as a pinned submodule (91bdd1e).

## 2026-12-07 — Repository rename and environment discrepancy
- Repository renamed fly-anesthesia → **propofly** (GitHub: kidd-anesthesia/propofly). Python package name `src/flyanesth/` kept unchanged for now, because CLAUDE.md and the prompt docs refer to it.
- **numpy version mismatch in the reference repo (91bdd1e):** Shiu's `environment.yml` pins numpy **1.24**, while `environment_full.yml` (a full Windows export) lists numpy **1.22.3**. We follow `environment.yml` (1.24), as the prompt specifies. The exact environment used to generate the shipped reference outputs is unknown. If Gate 1 fails narrowly, this is one hypothesis to test, not a parameter to tune.

## 2026-12-07 — Phase 1: environment and reference-model findings
- **Environment** (`environment.yml`, env name `propofly`, Miniforge/conda-forge, osx-arm64): python 3.10.22, brian2 2.5.1, numpy 1.24.4 — the pins from Shiu's `environment.yml` install natively on Apple Silicon. Channel is conda-forge only (Shiu lists Anaconda `defaults` first).
- **Compatibility pins added** (not upgrades; taken from Shiu's `environment_full.yml`): `cython=0.29.33` (unpinned, the solver picks Cython 3.3, which postdates brian2 2.5.1) and `setuptools=67.7.2` (brian2 2.5.1 imports `pkg_resources`, removed from current setuptools; Shiu used 67.8.0, which conda-forge does not carry, 67.7.2 is the nearest build).
- **C++ compiler — PENDING ADAM'S APPROVAL.** The brian2 2.5.1 conda package hard-requires conda-forge clang 14, which cannot parse the macOS 26 SDK headers, so Cython compilation fails (Brian raises; it does not silently fall back to numpy). With Apple's system clang 21 (`CC=/usr/bin/clang CXX=/usr/bin/clang++`), Cython compilation works and the toy network runs entirely on `CythonCodeObject`. Model parameters and pinned packages are unchanged; floating-point results are not expected to be bit-identical to Shiu's (he ran on Windows/MSVC anyway), so Gate 1 is a statistical comparison.
- **Reset `w = 0` (Shiu's `eq_rst = 'v = v_rst; w = 0; g = 0 * mV'`):** `w` is neither a neuron variable nor in the namespace. Brian 2.5.1 treats an assignment to an unknown name as a new *temporary local variable* (generated code: `cdef int64_t w; w = 0`), so the statement is a **no-op**: no error, and it does not touch the synaptic weight `w` (that lives on the Synapses object, not the neurons). Spike trains in a 10-neuron toy are identical with and without it; adding a `w` to the namespace or the caller's scope is ignored too. The `g = 0` part is real (pending input erased at each spike, see README limitations).
- **Provenance** records the absolute path and SHA-256 of the `model.py` actually imported (must be `external/Drosophila_brain_model/model.py`); `scripts/check_env.py` asserts this and Phase 4's `run.py` will do the same.

## 2026-12-07 — Phase 1 approved (Adam)
- **Compiler: option (a) approved.** Apple clang 21.0.0 (`/usr/bin/clang`, `/usr/bin/clang++`) replaces conda-forge clang 14, which cannot parse the macOS 26 SDK headers. Set inside the env with `conda env config vars set -n propofly CC=/usr/bin/clang CXX=/usr/bin/clang++` (not in shell startup files). Verified from a clean shell (`env -i`, CC unset beforehand, Brian cache cleared): the env picks it up and all 71 extensions recompile with it. `src/propofly/provenance.py::compiler_info()` records compiler path + version in every provenance JSON and refuses to run with any other compiler.
- **Reset `w = 0` is a no-op** (confirmed): the generated Cython code declares a throwaway local (`cdef int64_t w; w = 0`); spike trains are identical with and without it. It never touches synaptic weights.
- **setuptools 67.7.2 substituted for Shiu's 67.8.0** (67.8.0 is not on conda-forge; build tool only, no role in the simulation).
- **conda-forge only** (Shiu's environment.yml lists Anaconda `defaults` first).
- **Package renamed** `src/flyanesth` → `src/propofly`; CLAUDE.md, prompts/ and SETUP_GUIDE updated. (The earlier 2026-12-07 entry saying the old name was kept is superseded by this one.)
- Phase 0 scratch copy of Shiu's repo (outside this folder) deleted.

## 2026-12-07 — Phase 2: data integrity (v630), awaiting approval
- All 14 required checks PASS with exactly the expected numbers (127,400 neurons; 14,687,178 edges; 5,886,646 negative / 8,800,532 positive / 0 zero; sums +31,462,331 / −21,331,308; ID↔index columns agree on 100% of edges; 0 mixed-sign presynaptic neurons; 21/21 sugar GRNs and MN9 present). 21/21 pytest tests pass.
- Our root-ID→index map is identical to Shiu's own `flyid2i` construction for all 127,400 neurons.
- Float hazard quantified: in v630, 24,370 neurons share a float64 value with another neuron, so float-cast IDs cannot be told apart. MN9 becomes …264 (off by one) and is then not in the connectome. `ids.py` refuses float input.

## 2026-12-07 — Phase 2 approved (Adam); notes carried into Phase 3/4
- **Provenance host:** records the fixed label `propofly-mac-1` plus hardware (chip, RAM, core counts, macOS), never the real hostname. All provenance goes through `src/propofly/provenance.py`.
- **New CLAUDE.md rule 11:** gate results must come from a clean, committed working tree. `provenance.py` refuses to start or write a gate run otherwise; exploratory runs are labeled `tree_state: "dirty"`, `gate: false`.
- **Phase 4 memory budget (Adam's Mac: Apple M4, 16 GB RAM, 8 cores = 4 performance + 4 efficiency).** Loading the full v630 data took a 2.2 GB peak in `verify_data.py`. Each joblib worker loads its own copy of the data *before* Brian builds the 14.7M-synapse network on top of it, so per-worker peak will be at least ~2.2 GB plus Brian's synapse arrays. The `n_proc` recommendation must come from the measured pilot peak per worker (not a guess), leaving headroom for macOS and other apps (assume ~4 GB), i.e. n_proc ≤ floor(12 GB / measured per-worker peak), and not more than the 4 performance cores.

## 2026-12-07 — Phase 3: readout vs Shiu's shipped outputs, awaiting approval
- `src/propofly/readout.py` reproduces the golden numbers: MN9 67.03 ± 6.60 Hz (100 Hz file) and 93.27 ± 3.15 Hz (200 Hz file), population SD (ddof=0), 30 trials; sugar GRN mean 98.98 Hz and 196.75 Hz. Identical to Shiu's own `utils.get_rate` on the same files.
- The 200 Hz file was made at ~200 Hz, not the code's 150 Hz default (196.75 Hz is 3.25 Hz from 200, 46.75 Hz from 150).
- **Note for Phase 4's ±3% stimulus criterion:** even Shiu's reference sugar GRNs fire slightly *below* the commanded rate (−1.0% at 100 Hz, −1.6% at 200 Hz; per-neuron range 95.0–102.6 and 191.3–202.1 Hz). That fits within ±3%, but the margin at 200 Hz is ~1.4 percentage points. Likely contributor (unverified): with dt = 0.1 ms, two Poisson input events landing in one time step produce only one spike. Our Phase 4 run should show the same small deficit; it is not a reason to change anything.

## 2026-12-07 — Gate 1 stimulus criterion changed (Adam), BEFORE any Phase 4 data exists
- Made before any Phase 4 simulation was run: `results/raw/` is empty and `results/baseline/` holds no outputs (checked at the time of writing).
- **OLD:** sugar GRN measured rate within ±3% of the commanded rate.
- **NEW:** |our mean GRN rate − reference GRN rate| < 3 × SE of the difference (Welch, on per-trial means: for each trial, the mean rate over the 21 GRNs), the same test as MN9. The deficit vs the commanded rate is still reported, for information only.
- **Reason:** Shiu's reference itself is 1.6% below the commanded rate at 200 Hz (196.75 Hz) and 1.0% below at 100 Hz (98.98 Hz). The question for Gate 1 is whether we reproduce the reference, so the stimulus check compares with the reference, not with an idealized commanded rate.
- Welch SE uses sample variances (ddof=1): SE = sqrt(s₁²/n₁ + s₂²/n₂). (The MN9 SD *reported* alongside the golden numbers stays ddof=0, as in Shiu's `get_rate`.)
- Updated to match: prompts/01 Phase 4 step 4, SETUP_GUIDE Gate 1 line, `src/propofly/expected.py` (`GATE1`), `src/propofly/gate.py`, `tests/test_gate.py`.

## 2026-12-08 — Isolated sugar-GRN diagnostic approved (Adam)
- **(a) The stimulus shortfall is a 0.1 ms time-step artifact; network suppression of the GRNs was not detected at baseline.** The 21 sugar GRNs simulated with no synapses fall short of the commanded rate by the same amount as in Shiu's full-brain reference (100 Hz: isolated 99.14 ± 0.21 Hz over 100 precision trials vs reference 98.98, z = +0.53 pooling all 130 trials; 200 Hz: 196.31 ± 0.27 vs 196.75, z = −0.66). Theory (one dead step per spike, r/(1 + r·dt)) predicts 99.01 / 196.08 Hz, within 1 SE of the isolated runs. **Bound:** limited by the reference's 30 trials, a network effect smaller than ~1.5 Hz cannot be ruled out. Report: `results/diagnostics/isolated_grn_report.md`, data `results/diagnostics/isolated_grn.json` (clean tree @0d8d795). Same seeds gave identical per-trial rates in two separate processes.
- **(b) Correction of the Phase 3 mechanism.** The Phase 3 entry above says "two Poisson input events landing in one time step produce only one spike". That is wrong for Shiu's settings: PoissonInput with N = 1 delivers at most one event per step, so events cannot merge. The actual mechanism: an input event lifts v above threshold; the spike is emitted on the next step, and an input event arriving in that same step is applied before the reset and then erased by it (`g = 0`). One dead 0.1 ms step per spike → rate r/(1 + r·dt). (The Phase 3 entry is left as written; this entry supersedes it.)
- Implication for later phases: at baseline, network inhibition onto the GRNs is not detectable (bound above). This does not show it stays negligible when inhibition is scaled up in a perturbation sweep; GRN rates will be reported for every condition.

## 2026-12-08 — Phase 4 code; clean-tree exemption made explicit (Adam)
- **Dirty-tree exemption, tightened.** Before: a gate script could name its own output files at write time (`own_outputs`). Now: it must declare them by exact path *before* the run (`provenance.declare_outputs` → `start_run`); the list is fixed, recorded in the provenance JSON, and `write_provenance` takes no exemptions. Only files under `results/` with suffix .csv/.png/.json/.md can be declared (no patterns, no directories). Any other uncommitted change (a modified `.py`, config, doc, or the submodule) still fails a gate run, at start or at write. Tests: `tests/test_provenance.py` (including a modified `.py` failing with outputs exempt).
- **Phase 4 runner** moved from drafts into the repo: `src/propofly/run.py` (plan → run → provenance), `src/propofly/trial_worker.py` (one trial per fresh Python process, saved atomically as soon as it finishes), `src/propofly/gate1_eval.py`, `scripts/run_baseline.py`, `scripts/gate1.py`, `scripts/phase4_pipeline.py` (pilot → n_proc → both full runs → Gate 1, unattended).
- **Fresh process per trial** (instead of reused joblib workers), to avoid Brian recompiling every trial: Brian bakes growing object names (poissoninput_21, …) into the generated code. Shiu's code is unchanged. Accepted only if `scripts/check_runner_equivalence.py` shows identical spikes for identical seeds (result to be logged below).
- **Fresh-process runner accepted (2026-12-08).** `scripts/check_runner_equivalence.py`, 100 Hz baseline seeds 20261201–03, 3 trials each way: spikes **identical** for every trial (9,841 / 9,821 / 10,151 spikes). Reused worker (one PID): 2.7 s, then 18.3 s and 18.2 s per trial (recompiling), peak memory growing 3.08 → 3.86 → 4.00 GB. Fresh process: 26.6 s for the first trial (one-time compile), then 2.7 s per trial (3.7 s including process start), peak flat at ~3.06 GB. Brian cache: 11,150 files / 426.8 MB before, 11,210 / 429.4 MB after the fresh runs, 11,294 / 432.6 MB after the reused-worker runs. Result: `results/runner_check/runner_equivalence.json` (clean tree @b51a67f).

## 2026-12-08 — Gate 1 PASS (Adam approved)
- Baseline reproduction passed every Gate 1 criterion. Runs produced 2026-12-08 05:36–05:39 by `scripts/phase4_pipeline.py` from a clean, committed tree at **commit 23a2b00** (submodule 91bdd1e clean); outputs committed in the commit tagged `gate1-pass`.
- Welch |ours − reference| < 3 SE (ddof=1), 30 vs 30 trials:
  - MN9 100 Hz: 68.57 vs 67.03 Hz, diff +1.53, SE 1.57, **z = +0.98**
  - MN9 200 Hz: 93.30 vs 93.27 Hz, diff +0.03, SE 1.08, **z = +0.03**
  - Sugar GRN 100 Hz: 99.08 vs 98.98 Hz, diff +0.10, SE 0.48, **z = +0.20**
  - Sugar GRN 200 Hz: 196.63 vs 196.75 Hz, diff −0.12, SE 0.60, **z = −0.20**
- MN9 trial SD > 0 (5.28 and 4.92 Hz, ddof=0); raw spike checksums match; submodule clean during and after.
- Information only: GRN deficit vs commanded 0.92% (ref 1.02%) at 100 Hz, 1.68% (ref 1.62%) at 200 Hz.
- Pilot (100 Hz, 5 trials, 1 worker): per-worker peak 3,063 MB; trial 0 rerun identical. n_proc = min(4, floor(12,288 / 3,063)) = 4 for these runs.
- Observation, not a criterion: MN9 trial SD at 200 Hz is 4.92 Hz (ours) vs 3.15 Hz (reference); at 100 Hz 5.28 vs 6.60.
- Outputs: `results/baseline/gate1_report.md`, `gate1_summary.csv`, `gate1_mn9_per_trial.png`, `gate1.provenance.json`, both run provenance files, `phase4_pipeline_report.md`; pilot in `results/pilot/`. Raw spikes in `results/raw/` (gitignored; sha256 in provenance).

## 2026-12-08 — After Gate 1 (Adam)
- **Default n_proc = 3 for all future runs** (`config/compute.yaml`). Reason: memory headroom for perturbation code. Measured ~3.06 GB per worker; 4 workers = 12.25 GB, essentially the whole 12 GiB budget. 3 workers ≈ 9.2 GB leaves ~3 GB of margin if perturbed networks use more memory. The memory rule (floor(12 GiB / measured peak), max 4 cores) still applies as a ceiling.
- Pipeline header: macOS has no `setsid` command; the launch line now uses perl's `POSIX::setsid` (what was actually run for Phase 4).
- Exploratory (not a gate run): 100 extra trials at 200 Hz, seeds 20261501–20261600, to see whether our wider MN9 SD (4.92 vs 3.15 Hz) persists. `scripts/explore_mn9_sd.py`, outputs in `results/exploratory/`. Report only.

## 2026-12-08 — 200 Hz MN9 spread gap: known, non-gating discrepancy (Adam)
- Our MN9 trial-to-trial SD at 200 Hz is wider than the reference's (5.20 Hz over 100 new trials, 5.00 Hz in the Gate 1 run, vs 3.20 Hz; Brown-Forsythe p = 0.009), while the means agree (92.73 / 93.30 vs 93.27 Hz). At 100 Hz ours is narrower (5.28 vs 6.60). Exploratory report: `results/exploratory/mn9_sd_200hz_report.md`.
- Classified as a **known, non-gating discrepancy**. Gate 1 stands.
- Our sugar GRN rate matches the reference at 200 Hz (196.63 vs 196.75 Hz, z = −0.20), which argues against the explanation that the reference file was not made at 200 Hz. Remaining candidates: platform / RNG differences (Windows/MSVC vs macOS/Apple clang, numpy version) or chance.
- **Stage 2 is unaffected:** every dose is normalized to our own k = 1 run with paired seeds, so the reference's spread does not enter any perturbation comparison.

## 2026-12-08 — Stage 2 pre-registration
- **Stage 2 criteria locked before any perturbation run on the full connectome.** `docs/stage2_preregistration.md` copies the Design, Analysis and Go/no-go sections of `prompts/02_inhibitory_gain_sweep.md` verbatim (checked by script: each section body is an exact substring of the prompt). Written at commit 9a1de80; committed and tagged `prereg-stage2`, tag pushed publicly as evidence of pre-specification.
- No perturbation code exists yet (`src/propofly/perturb.py` is a docstring only); no perturbed simulation has been run.
- README "Perturbation design" and `docs/perturbation_design.md` updated to match. The stimulus-delivery check is now criterion V3 (GRN rate at each dose vs our own k = 1 rate, Welch 3 × SE); the older "fires at the commanded rate" wording is removed from the design.

## 2026-12-08 — Stage 2 Phase 1: perturbation code and identity check (awaiting approval)
- `src/propofly/perturb.py`: pure `scale_weights` (new float64 array; pristine never written, and made read-only in the worker); masks from pristine weights only (`inhibitory` = pristine < 0; `random_edge` = exactly 5,886,646 edges from a recorded seed, regardless of sign); per-condition log with unmasked-sum (exact) and masked-sum (× k) checks and the pristine SHA-256; synapse-order check (Brian `syn.i`/`syn.j` vs parquet indices, element by element) before any weight is assigned; neuron-order permutation helper.
- Worker hook (`trial_worker.run_trial_perturbed`): calls Shiu's own `create_model`, then the override, then Shiu's `poi`, `silence([])`, `Network`, `run`, `get_spk_trn`, the same calls in the same order as his `run_trial`. Shiu's code unchanged. Unperturbed runs (`perturbation=None`) still call `run_trial` itself; Gate 1 experiment names are unchanged (tested).
- Tests 1–7 pass (87 tests total). Toy known-answer network: target 39 → 33 → 24 → 13 spikes/s at k = 1, 2, 4, 8; k = 1 identical to Shiu's `run_trial` on the toy.
- **Full-brain identity check (V1):** k = 1 through the perturbation worker, 100 Hz, Gate 1 seeds, trials 0–4: spikes **bit-identical** to Gate 1 for all 5 trials (9,841 / 9,821 / 10,151 / 9,884 / 10,050 spikes). Clean tree @ce037e7. Synapse order verified for all 14,687,178 synapses. `results/stage2/phase1_identity_check.json`. No k ≠ 1 was run on the full connectome.
- **Memory with the override in place:** single-worker peak 3,648 MB (vs 3,063 MB without; the extra ~0.6 GB is the second read of the edge table). Planned n_proc = 3 (config default): 3 × 3.65 ≈ 10.9 GB, within the 12 GiB budget (memory rule allows floor(12,288 / 3,648) = 3).
