# CLAUDE.md — standing rules for this repository

Project lead: Adam Kidd, MD (product lead, not a hands-on coder). He approves every stop-gate.
Purpose: add anesthetic-like perturbations to the Shiu et al. 2024 Drosophila LIF brain model and measure a behavioral readout (MN9 firing). We are NOT building a simulator.

## Hard rules
1. **Never edit `external/Drosophila_brain_model/`.** It is a pinned submodule (commit 91bdd1e). Wrap it; don't patch it. `git -C external/Drosophila_brain_model status` must always be clean.
2. **Never tune a model parameter to make a result match.** If the baseline doesn't reproduce, STOP and report. Parameters stay as Shiu published them unless Adam approves a change in `docs/decisions.md`.
3. **Root IDs are int64 in code and strings in YAML/JSON.** Never let pandas or JSON turn them into floats. Assert the dtype after every load.
4. **One mapping function.** All root ID ↔ Brian index conversion goes through `src/propofly/ids.py`. Missing IDs raise; never silently skip, filter, or `.get()` them.
5. **Readouts are zero-filled.** A neuron that never spikes has rate 0.0 in every trial. It is never missing or NaN.
6. **No in-place weight mutation across conditions.** Every condition builds its weights from the pristine source array.
7. **No implicit defaults.** Stimulus rate, trial count, duration, connectome version and seed base are passed explicitly. Always `copy.deepcopy` any params dict, never edit `default_params`.
8. **Cache keys include a parameter hash.** Shiu's `run_exp` skips experiments whose output file already exists, so experiment names must encode a hash of every parameter that matters.
9. **Every run writes provenance JSON**: git commit (repo + submodule), connectome version, all params, seeds per trial, package versions, compiler path + version, wall time, peak memory, host (fixed label `propofly-mac-1` plus hardware; never the real hostname). Written through `src/propofly/provenance.py`.
10. **No perturbation code before Gate 1 (baseline reproduction) is approved.**
11. **Gate results come only from a clean, committed working tree** (repo and submodule; untracked files count). `provenance.py` refuses to start or write a gate run if the tree is dirty or HEAD changes mid-run. Exploratory runs may proceed on a dirty tree but are labeled `tree_state: "dirty"`, `gate: false`, and can never be cited for a gate. The only exemption: result files the gate script declares by exact path *before* the run (`provenance.declare_outputs`: files under `results/` with suffix .csv/.png/.json/.md). Code, configs and docs can never be declared, so any change to them still fails a gate run.

## Working style
- Work only on the phase you were asked to do. End each phase with the STOP report template from the active prompt doc, then wait.
- Plain-language reports. Adam is a physician, not a software engineer. Say what was checked, what passed, what failed, and what you're unsure about.
- If you notice a risk that isn't covered, flag it. Don't quietly work around it.
- Commit locally at approved stop-gates with clear messages. Push only when Adam says so.
- Big data stays out of git: `results/raw/` is gitignored, and only small summaries plus provenance are committed.

## Known facts (verified 2026-12-01 against commit 91bdd1e; tests should assert these)
- v630: 127,400 neurons; 14,687,178 edges; 5,886,646 negative and 8,800,532 positive weights; 0 zero weights; no neuron has mixed-sign outputs; edge index ↔ ID columns agree 100%.
- v783 (Shiu's file): 138,639 neurons; 15,091,983 edges; 6,032,681 negative edges. Sugar GRN `720575940620900446` is ABSENT in v783.
- MN9 = `720575940660219265` (present in both versions).
- `model.py` default `r_poi` = 150 Hz, but the shipped `results/example/sugarR.parquet` was generated at ~200 Hz.
- Reference MN9 (v630, 30 trials, from shipped outputs): 67.0 ± 6.6 Hz at 100 Hz input; 93.3 ± 3.2 Hz at ~200 Hz input.
- Shiu's `silence()` zeroes only OUTGOING synapses, even though the README says "to and from".
