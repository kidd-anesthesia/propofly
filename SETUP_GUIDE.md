# Setup Guide — Anesthetic Perturbation Layer on the Shiu et al. 2024 Fly Brain Model

Adam Kidd, MD · prepared 2026-12-01 · keep this file in the repo root (it is not the public README)

---

## 0. Five things I checked in Shiu's actual repo that change your plan

I cloned `philshiu/Drosophila_brain_model` (last commit `91bdd1e`, 14 Sep 2024) and inspected the code and data. I did **not** run a simulation here, so runtime numbers below are from Shiu's own notes, not measured.

1. **The published paper used FlyWire v630, not v783.** The repo defaults to v630 (127,400 neurons); v783 (138,639 neurons in Shiu's file) is a config switch. "Reproduce the published baseline" therefore means **v630**. Move to v783 only after that passes, as a separate step.
2. **One of the 21 sugar-neuron IDs does not exist in v783** (`720575940620900446`). If code quietly skips missing IDs, you stimulate 20 neurons instead of 21, MN9 drops a little, and nothing errors. This is exactly the kind of silent bug you are worried about.
3. **Shiu ships reference outputs** (`results/example/`). From them, MN9 averages **67.0 ± 6.6 Hz** with 100 Hz sugar input and **93.3 ± 3.2 Hz** with 200 Hz input (30 trials, v630). These are your known answers, and you can check against them before you run anything.
4. **The code's default stimulus rate (150 Hz) doesn't match the shipped reference (~200 Hz).** The tutorial says 200 Hz; `model.py` says 150 Hz. If you run with defaults and compare against `sugarR.parquet`, you'll get a mismatch and may be tempted to tune something to close it. Always set the rate explicitly.
5. **Your "inhibitory" weights include glutamate.** Shiu's sign rule treats GABA *and* glutamate as inhibitory (fly glutamate often acts through GluCl channels). About 40% of edges are negative (5.89M of 14.69M in v630). The data files carry only an excitatory/inhibitory flag, so you can't separate GABA from glutamate without joining FlyWire's neurotransmitter predictions. Call the minimal perturbation **"inhibitory gain"** in the README, not "GABA-A". A GABA-only version can be step 2b.

**Paper alignment (do this before you cite the repo):** Section 2 "Proposed" of your manuscript says the experiment would abolish *righting and locomotion*. Shiu's model is brain-only, with no ventral nerve cord or body, so this repo can't measure either. Change that sentence to proboscis extension / MN9 firing, or the citation will promise something the repo can't deliver.

---

## 1. Repo structure

```
propofly/
├── README.md                  public plan, data sources, citations, design (draft included)
├── CLAUDE.md                  standing rules Claude Code reads every session (included)
├── SETUP_GUIDE.md             this file
├── LICENSE                    MIT (choose on GitHub at creation)
├── CITATION.cff               so the paper and Zenodo cite it correctly (template included)
├── environment.yml            pinned env (created in Prompt 01, Phase 1)
├── .gitignore                 (included)
├── external/
│   └── Drosophila_brain_model/   git submodule pinned at 91bdd1e — NEVER edited
├── config/
│   ├── neurons.yaml           sugar GRN + MN9 root IDs per connectome version (stored as strings)
│   └── baseline.yaml          rate, trials, duration, connectome version — explicit, no defaults
├── src/propofly/
│   ├── ids.py                 the ONLY place root ID ↔ Brian index mapping happens
│   ├── data.py                load + validate connectome (dtype and count assertions)
│   ├── readout.py             per-trial MN9 rate, zero-filled
│   ├── run.py                 wraps Shiu's run_exp; writes provenance JSON per run
│   └── perturb.py             empty until Gate 1 passes
├── scripts/                   verify_data.py, check_golden.py, run_baseline.py
├── tests/                     pytest; the silent-bug tripwires live here
├── notebooks/
│   └── colab_baseline.ipynb   reader-facing reproduction (built after the Mac run works)
├── prompts/                   01_scaffold_and_baseline.md (included), 02_…, 03_…
├── docs/
│   ├── perturbation_design.md
│   └── decisions.md           dated decision log, incl. go/no-go
└── results/
    ├── baseline/              small summary CSV + provenance JSON (committed)
    └── raw/                   spike parquet files (gitignored — they get large)
```

Why a **submodule** instead of copying Shiu's code: it pins the exact commit, avoids redistributing ~180 MB of connectome data, keeps his MIT-licensed code clearly separate from yours, and makes "I didn't modify the reference model" verifiable with `git diff`.

---

## 2. Compute setup

**Recommendation: run on your Mac, not Colab.** Keep Colab as the reproduction path for readers.

The main reason is the workflow, not speed. When the simulation runs locally, Claude Code can run it, read the outputs, and run the checks itself before each stop-gate. With Colab, every run turns into copy-pasting between the browser and VS Code, and that loop is where unverified results slip through.

| | Mac (primary) | Free Colab (readers / fallback) |
|---|---|---|
| Who runs it | Claude Code, directly | You, by hand |
| Cores | your Mac's cores (`n_proc`) | typically 2 |
| Baseline (30 trials) | likely a few minutes (unmeasured) | ~20 min per Shiu's notebook |
| Dose sweep (8 doses × 30) | roughly 8× baseline | ~2.5–3 h, at risk of idle disconnects |
| GPU | irrelevant | **irrelevant.** Shiu's Brian 2 code is CPU-only, so a T4 runtime buys nothing |

**One-time Mac setup** (about 20 min):

1. `xcode-select --install`. Brian 2 needs a C++ compiler for fast code generation. Without one it falls back to a much slower mode, and it does so quietly.
2. Install Miniforge (conda) if you don't already have conda.
3. Check **About This Mac → chip and memory**. Each parallel worker loads the whole ~15M-edge network into memory, so on an 8 GB Mac `n_proc` has to stay low. Prompt 01 has Claude Code measure peak memory on a 5-trial pilot before any full run.

**Colab notebook rules** (for later, when you build `colab_baseline.ipynb`):

- CPU runtime. Clone with `--recurse-submodules`.
- Mount Google Drive and write every condition's output to Drive *as it finishes*, so a disconnect loses one condition, not the whole sweep.
- Pin the same package versions as `environment.yml` and print them in the first cell.

**Budget reality:** baseline reproduction is cheap. The minimal sweep is about one evening of Mac compute, or one babysat Colab afternoon. Pilot every sweep at 10 trials per dose before running 30.

---

## 3. Silent-bug register (ranked by how plausible the wrong curve would look)

Each item is a tripwire built into the prompt docs as a test or assertion.

| # | Bug | Why it produces a believable wrong curve | Tripwire |
|---|---|---|---|
| 1 | **Silent neurons vanish from the rate table.** Shiu's `get_rate` only lists neurons that spiked at least once. | At high doses MN9 goes completely silent, so its row disappears. Those points drop out of the fit, which leaves a clean curve missing exactly the doses where the effect is complete. | Zero-filled readout; test with a fake run where MN9 never fires → must return 0.0, not missing |
| 2 | **Stale cached results.** `run_exp` silently *skips* any experiment whose output file already exists. | You change a parameter, keep the experiment name, and get the old result back. Nothing errors. | Experiment names include a hash of all parameters; provenance JSON checked against the requested params |
| 3 | **Compounding in-place scaling.** `w *= k` on a reused weight array. | A sweep of 1, 2, 4 actually applies 1, 2, 8. The curve is smooth and wrong. Later it also fakes "hysteresis". | Every condition recomputes weights from the pristine source; test sums weights before and after |
| 4 | **Root IDs stored as floats.** IDs are ~7.2×10¹⁷, beyond float64's exact range. | I checked: `720575940596125868` → float → `…825824`. A different neuron, or no match at all. | IDs are int64 in code and strings in YAML/JSON; tests assert dtype |
| 5 | **Dropped stimulus neurons** (v783 sugar ID, or any filter-to-present logic) | Fewer inputs shift the baseline slightly, and nothing errors. | Hard assert 21/21 found; no `.get()` or `isin` filtering on stimulus lists |
| 6 | **Mutable default params.** Shiu's tutorial edits the module-level `default_params` dict in place. | Every later run inherits the 100 Hz edit. | Always `deepcopy`; rate is always passed explicitly |
| 7 | **Perturbation leaks into the stimulus** | If scaling touches the input pathway, the "dose" also changes the drive. | Sugar GRN measured rate ≈ commanded rate in *every* condition |
| 8 | **Wrong edge set scaled** | Scaling the wrong set (e.g., all weights, or the wrong sign) still yields a monotonic curve. | Assert number of modified edges = 5,886,646 (v630) and excitatory weight sum unchanged to the integer |
| 9 | **Identical trials** (one seed reused for all 30) | Error bars collapse and the fit looks very precise. | Test that trial-to-trial SD > 0; seeds recorded per trial |
| 10 | **Index misalignment** between the neuron table and the edge table | Any reorder or drop of rows rewires the brain without warning. | Test: shuffle neuron row order, remap, rerun a short pilot → MN9 is statistically unchanged |
| 11 | **Extrapolated half-max** | The Hill fit reports a k₅₀ beyond the highest dose tested. | Report k₅₀ only if the tested range brackets it; otherwise report "> k_max" |

There is also a modeling trap that isn't a code bug. In this LIF form (`dv/dt = (v₀ − v + g)/τ_m`), shortening τ_m to mimic a K2P leak also changes how strongly synaptic input drives the neuron. It is not a pure "more leak" knob. This matters for step 4, not for the minimal version.

---

## 4. Step-by-step

### Weekend 1 (Dec 5–6): repo live, no simulations

1. github.com → New repository → `propofly`, **Public**, add MIT license, no README (you have one).
2. VS Code → clone it → unzip this starter kit into the folder.
3. Open Claude Code and say: *"Read `prompts/01_scaffold_and_baseline.md` and do Phase 0 only."*
4. Work through Phases 0–3, approving at each STOP. Phase 3 checks the readout against Shiu's shipped outputs without running a single simulation.
5. Push. The repo is now public with a plan and verified data integrity.

### Weekend 2 (Dec 12–13): baseline reproduction (Gate 1)

6. Phase 4: 5-trial pilot (measures time and memory), then 30 trials at 100 Hz and 200 Hz on v630.
7. Gate 1 passes if MN9 and the sugar GRN rate both match the reference within tolerance (Welch, 3 × SE; changed 2026-12-07, see docs/decisions.md). If it fails, **stop and debug. Do not tune parameters.**

### By ~Dec 19: citable

8. Zenodo → sign in with GitHub → switch the repo on. Do this **first**, because Zenodo only archives releases made after it's enabled.
9. Finalize the README, then create GitHub Release `v0.1.0`. Zenodo archives it and gives you a **DOI**. Journals prefer a DOI to a bare GitHub URL. Cite it in the commentary with a status note such as "analysis plan and baseline reproduction; perturbation results pending".
10. Fix the "righting and locomotion" sentence in Section 2 (see §0).

### January (2–3 weekends): minimal experiment, then go/no-go

11. Prompt 02: inhibitory-gain sweep (k = 1, 1.25, 1.5, 2, 3, 4, 6, 8), pilot at 10 trials, then 30. Controls: k = 1 identity, k < 1 direction check, random-edge control.
12. Prompt 03: Hill fit, bootstrap CI, figures.
13. **Go/no-go by ~Jan 24**, logged in `docs/decisions.md`:
    - **GO:** baseline passed, all tripwires green, MN9 declines with dose, k₅₀ bracketed with a usable CI, and the inhibitory curve differs from the random-edge control.
    - **NO-GO (informative):** a flat, non-monotonic, or non-specific effect. Your paper already says that failure would be informative, so write it up as such.
    - **NO-GO (broken):** baseline or tripwires fail. Don't interpret anything.

### February: freeze for the ITE. March: ASA abstract only if GO.

Step 4 (NMDA-like, K2P-like, washout, order of failure, unfolding) waits until after the abstract. Two cautions for when you get there:

- **NMDA-like:** fly central excitation is mostly cholinergic (nicotinic), and the model has no Mg²⁺ block or voltage dependence. Scaling excitatory weights is "excitatory gain reduction", not NMDA antagonism. Name it that way.
- **Washout/hysteresis:** this model has no plasticity, so a true washout should be essentially instant. Any hysteresis you see is either network state or bug #3. Prove which before reporting it.

---

## 5. Working rhythm with Claude Code

- One prompt doc per stage. Claude Code reads `CLAUDE.md` automatically every session.
- At every STOP, Claude Code reports using the template in the prompt. You approve or redirect. Local commits are fine; push only when you say so.
- If a result surprises you, start a debug loop, not a new feature. Ask: "which tripwire would have caught this, and why didn't it?"
- Results are not real until the provenance JSON exists and the tests pass.
