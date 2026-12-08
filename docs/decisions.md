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
