"""Diagnostic: do the sugar GRNs fire below the commanded rate even with NO network input?

The 21 sugar GRNs are simulated alone: a NeuronGroup built exactly as Shiu's create_model() builds
neurons (same equations, threshold, reset, refractoriness, namespace, initial values), with input
from Shiu's own poi() function, and no synapses. Compared with:
  - the analytic time-step expectation:
        PoissonInput(N=1) gives at most one event per 0.1 ms step (Binomial(1, r*dt)), applied in
        the 'synapses' slot (after the threshold check, before the reset). An event pushes v above
        threshold; the spike fires on the NEXT step, and any event arriving in that step is erased
        by the reset (v = v_rst). One dead step per spike -> output rate r/(1+p), deficit
        p/(1+p), p = r*dt.
  - Shiu's shipped full-brain reference (per-trial mean GRN rate, Welch 3 x SE).
Report only.

Robustness: every trial is checkpointed to `checkpoint_dir` as soon as it finishes (atomic write);
a rerun resumes from the checkpoints, so a crash loses at most the trial in progress. Progress and
an ETA are printed after each trial. At the end it writes results/diagnostics/isolated_grn.json
(with provenance) and a plain-language results/diagnostics/isolated_grn_report.md.

Run:  conda run --no-capture-output -n propofly python -u scripts/diag_isolated_grn.py
"""
import copy
import hashlib
import json
import os
import sys
import time
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

REPO = Path(__file__).resolve().parents[1]
SHIU = REPO / "external" / "Drosophila_brain_model"
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(SHIU))

import brian2  # noqa: E402
from brian2 import NeuronGroup, SpikeMonitor, Network, prefs, ms, Hz, defaultclock  # noqa: E402
import model as shiu_model  # noqa: E402

from propofly.gate import commanded_deficit, welch_compare  # noqa: E402
from propofly.ids import load_neuron_ids  # noqa: E402
from propofly.provenance import declare_outputs, start_run, write_provenance  # noqa: E402
from propofly.readout import per_trial_rates  # noqa: E402

RUN = start_run("scripts/diag_isolated_grn.py", gate=False, declared_outputs=declare_outputs(
    [REPO / "results" / "diagnostics" / "isolated_grn_report.md"]))
prefs.codegen.target = "cython"
CFG_PATH = REPO / "config" / "diag_isolated_grn.yaml"
cfg = yaml.safe_load(CFG_PATH.read_text())
sugar = load_neuron_ids(REPO / "config" / "neurons.yaml", cfg["connectome"])["sugar_grn_right"]
N = len(sugar)
assert N == 21
REFERENCE = {100: "sugarR_100Hz.parquet", 200: "sugarR.parquet"}
assert Path(shiu_model.__file__).resolve() == (SHIU / "model.py").resolve()

# checkpoints live in a folder keyed by a hash of the config + submodule commit, so a changed
# config can never resume from stale trials
ckpt_key = hashlib.sha256((CFG_PATH.read_text() + RUN["git_at_start"]["submodule_commit"]).encode()).hexdigest()[:10]
CKPT = REPO / cfg["checkpoint_dir"] / ckpt_key
CKPT.mkdir(parents=True, exist_ok=True)


def log(msg):
    print(f"[{datetime.now().strftime('%H:%M:%S')}] {msg}", flush=True)


def simulate(r_hz, t_run, seed):
    """One isolated trial. Returns spike counts per GRN (length 21)."""
    params = copy.deepcopy(shiu_model.default_params)
    params["r_poi"] = r_hz * Hz
    params["t_run"] = t_run
    brian2.seed(seed)
    neu = NeuronGroup(N, model=params["eqs"], method="linear", threshold=params["eq_th"],
                      reset=params["eq_rst"], refractory="rfc", namespace=params)
    neu.v = params["v_0"]
    neu.g = 0
    neu.rfc = params["t_rfc"]
    pois, neu = shiu_model.poi(neu, list(range(N)), [], params)   # Shiu's own input function
    mon = SpikeMonitor(neu)
    net = Network(neu, mon, *pois)
    net.run(t_run)
    assert len(mon.t) == 0 or float(mon.t[-1] / ms) <= float(t_run / ms)
    return np.bincount(np.asarray(mon.i), minlength=N)


# ---------------------------------------------------------------- job list (requested parts first)
jobs = []
for r in cfg["r_poi_hz"]:
    jobs += [("main", r, i, cfg["seed_base"] + i, cfg["t_run_ms"]) for i in range(cfg["n_run"])]
for r in cfg["r_poi_hz"]:
    jobs += [("precision", r, i, cfg["precision_seed_base"] + i, cfg["precision_t_run_ms"])
             for i in range(cfg["precision_n_run"])]


def ckpt_path(kind, r, i):
    return CKPT / f"{kind}_{r}Hz_trial{i:03d}.json"


done = sum(ckpt_path(k, r, i).exists() for k, r, i, _, _ in jobs)
log(f"checkpoints: {CKPT.relative_to(REPO)}; {done}/{len(jobs)} trials already on disk")
t_start, n_new = time.perf_counter(), 0
for kind, r, i, seed, t_ms in jobs:
    p = ckpt_path(kind, r, i)
    if p.exists():
        continue
    t0 = time.perf_counter()
    counts = simulate(r, t_ms * ms, seed)
    rec = {"kind": kind, "r_hz": r, "trial": i, "seed": seed, "t_run_ms": t_ms,
           "counts": counts.tolist(), "wall_s": time.perf_counter() - t0}
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(rec))
    os.replace(tmp, p)                     # atomic: a crash never leaves a half-written trial
    done += 1
    n_new += 1
    per = (time.perf_counter() - t_start) / n_new
    log(f"{kind:9s} {r} Hz trial {i + 1:3d}: {counts.mean() * 1000 / t_ms:7.2f} Hz mean, "
        f"{rec['wall_s']:.1f} s | {done}/{len(jobs)} done, ETA {per * (len(jobs) - done) / 60:.1f} min")


def load_rates(kind, r, n):
    recs = [json.loads(ckpt_path(kind, r, i).read_text()) for i in range(n)]
    assert [x["trial"] for x in recs] == list(range(n))
    counts = np.array([x["counts"] for x in recs])                  # (n, 21)
    t_s = np.array([x["t_run_ms"] for x in recs])[:, None] / 1000
    return (counts / t_s).mean(axis=1), counts                        # per-trial mean over 21 GRNs


# ---------------------------------------------------------------- analysis
dt_s = float(defaultclock.dt / brian2.second)
results, lines = {}, []
for r in cfg["r_poi_hz"]:
    iso_tm, _ = load_rates("main", r, cfg["n_run"])
    pre_tm, _ = load_rates("precision", r, cfg["precision_n_run"])
    iso = commanded_deficit(iso_tm, r)
    pre = commanded_deficit(pre_tm, r)
    iso_se = iso_tm.std(ddof=1) / np.sqrt(len(iso_tm))
    pre_se = pre_tm.std(ddof=1) / np.sqrt(len(pre_tm))
    p = r * dt_s
    theory_rate, theory_pct = r / (1 + p), 100 * p / (1 + p)

    ref_df = pd.read_parquet(SHIU / "results" / "example" / REFERENCE[r])
    ref_tm = per_trial_rates(ref_df, sugar, 30, 1.0).mean(axis=0)
    ref = commanded_deficit(ref_tm, r)
    w = welch_compare(iso_tm, ref_tm)
    w_all = welch_compare(np.concatenate([iso_tm, pre_tm]), ref_tm)   # all 130 isolated trials
    z_theory = (pre["mean_hz"] - theory_rate) / pre_se

    results[str(r)] = {
        "theory": {"p": p, "rate_hz": theory_rate, "deficit_pct": theory_pct},
        "isolated_30_trials": {**iso, "se_hz": float(iso_se), "per_trial_mean_hz": iso_tm.tolist()},
        "isolated_precision_100_trials": {**pre, "se_hz": float(pre_se), "z_vs_theory": float(z_theory)},
        "reference_full_brain": {**ref, "file": REFERENCE[r]},
        "isolated30_vs_reference_welch": w,
        "isolated_all130_vs_reference_welch": w_all,
    }
    lines += [
        f"### {r} Hz commanded",
        "",
        "| | GRN rate (Hz) | deficit vs commanded |",
        "|---|---|---|",
        f"| Theory: one dead 0.1 ms step per spike | {theory_rate:.2f} | {theory_pct:.2f}% |",
        f"| Isolated, 30 trials (requested) | {iso['mean_hz']:.2f} ± {iso_se:.2f} SE | {iso['deficit_pct']:.2f}% |",
        f"| Isolated, 100 extra trials (precision) | {pre['mean_hz']:.2f} ± {pre_se:.2f} SE | {pre['deficit_pct']:.2f}% |",
        f"| Shiu full-brain reference, 30 trials | {ref['mean_hz']:.2f} | {ref['deficit_pct']:.2f}% |",
        "",
        f"- Precision run vs theory: {z_theory:+.2f} SE.",
        f"- Isolated (30) − full-brain reference: {w['diff']:+.2f} Hz, SE {w['se']:.2f}, z = {w['z']:+.2f} → "
        f"{'no detectable difference' if w['pass'] else '**DIFFERENT** (|z| ≥ 3)'}.",
        f"- Isolated (all 130) − full-brain reference: {w_all['diff']:+.2f} Hz, SE {w_all['se']:.2f}, "
        f"z = {w_all['z']:+.2f} → {'no detectable difference' if w_all['pass'] else '**DIFFERENT** (|z| ≥ 3)'}.",
        "",
    ]

# interpretation rule set by Adam before the run:
#   isolated deficit ≈ full-brain deficit -> time-step artifact
#   isolated deficit < full-brain deficit -> network inhibition reaches the GRNs (FLAG)
flags = [r for r in results if results[r]["isolated_all130_vs_reference_welch"]["z"] >= 3]
verdict = (f"**FLAG:** at {', '.join(flags)} Hz the isolated GRNs fire significantly faster (smaller deficit) "
           "than in the full brain. That means network inhibition reaches the GRNs, so an inhibitory-gain "
           "sweep would partly reduce the stimulus itself." if flags else
           "At both rates the isolated deficit is statistically indistinguishable from the full-brain "
           "reference deficit, so the reference's shortfall vs the commanded rate is explained by the "
           "0.1 ms time step (input lost during the spike/reset step), not by network inhibition. "
           "Caveat: 'indistinguishable' is limited by the reference's 30 trials (SE ≈ 0.4–0.5 Hz); "
           "a network effect smaller than ~1.5 Hz could not be ruled out here.")

report = REPO / "results" / "diagnostics" / "isolated_grn_report.md"
report.parent.mkdir(parents=True, exist_ok=True)
report.write_text("\n".join([
    "# Diagnostic: sugar GRNs simulated in isolation",
    "",
    f"Generated {datetime.now().strftime('%Y-%m-%d %H:%M')} by `scripts/diag_isolated_grn.py`. Report only; nothing was changed.",
    "",
    "**Setup.** The 21 right-hemisphere sugar GRNs, built with Shiu's neuron equations, threshold, reset and "
    "refractoriness, driven by Shiu's own `poi()` Poisson input (N = 1, weight w_syn × f_poi = 68.75 mV, "
    "refractory 0 ms), with **no synapses**. dt = 0.1 ms. Seeds: "
    f"{cfg['seed_base']}+i (30 requested trials), {cfg['precision_seed_base']}+i (100 extra trials).",
    "",
    "**Theory.** Brian's PoissonInput with N = 1 delivers at most one event per time step, after the "
    "threshold check and before the reset. An event lifts v above threshold; the spike is emitted on the "
    "next step, and an event arriving in that same step is erased by the reset. One dead step per spike "
    "gives an output rate r/(1 + r·dt).",
    "",
    *lines,
    "## Verdict",
    "",
    verdict,
    "",
    "Our own full-brain runs (Phase 4) have not been done yet; this compares with Shiu's shipped reference.",
    "",
]) + "\n")

out = REPO / "results" / "diagnostics" / "isolated_grn.json"
rec = write_provenance(RUN, out, {"config": cfg, "dt_s": dt_s, "checkpoints": str(CKPT.relative_to(REPO)),
                                  "model_py_path": shiu_model.__file__, "flags": flags,
                                  "results": results})
log(f"DONE. Report: {report.relative_to(REPO)}; data: {out.relative_to(REPO)} (tree_state={rec['tree_state']})")
print("\n" + report.read_text(), flush=True)
