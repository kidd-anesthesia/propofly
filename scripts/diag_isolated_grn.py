"""Diagnostic: do the sugar GRNs fire below the commanded rate even with NO network input?

The 21 sugar GRNs are simulated alone: a NeuronGroup built exactly as Shiu's create_model() builds
neurons (same equations, threshold, reset, refractoriness, namespace, initial values), with input
from Shiu's own poi() function, and no synapses. Compared with:
  - the analytic time-step expectation (derived in docs/decisions.md):
        PoissonInput(N=1) gives at most one event per 0.1 ms step; an event pushes v above
        threshold, the spike fires on the NEXT step, and any event in that step is erased by the
        reset. One dead step per spike -> output rate = r / (1 + r*dt), deficit = p/(1+p), p = r*dt.
  - Shiu's shipped full-brain reference (same per-trial-mean GRN rate, Welch 3 x SE).
Report only. Run:  conda run -n propofly python scripts/diag_isolated_grn.py
"""
import copy
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

REPO = Path(__file__).resolve().parents[1]
SHIU = REPO / "external" / "Drosophila_brain_model"
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(SHIU))

import brian2  # noqa: E402
from brian2 import NeuronGroup, SpikeMonitor, Network, prefs, ms, Hz, mV, defaultclock  # noqa: E402
import model as shiu_model  # noqa: E402

from propofly.gate import commanded_deficit, welch_compare  # noqa: E402
from propofly.ids import load_neuron_ids  # noqa: E402
from propofly.provenance import start_run, write_provenance  # noqa: E402
from propofly.readout import per_trial_rates  # noqa: E402

RUN = start_run("scripts/diag_isolated_grn.py", gate=False)
prefs.codegen.target = "cython"
cfg = yaml.safe_load((REPO / "config" / "diag_isolated_grn.yaml").read_text())
sugar = load_neuron_ids(REPO / "config" / "neurons.yaml", cfg["connectome"])["sugar_grn_right"]
N = len(sugar)
assert N == 21
REFERENCE = {100: "sugarR_100Hz.parquet", 200: "sugarR.parquet"}
assert Path(shiu_model.__file__).resolve() == (SHIU / "model.py").resolve()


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


dt_s = float(defaultclock.dt / brian2.second)
results = {}
print(f"dt = {dt_s * 1e3} ms; isolated 21 GRNs; {cfg['n_run']} trials x {cfg['t_run_ms']} ms\n")
for r in cfg["r_poi_hz"]:
    t_run_s = cfg["t_run_ms"] / 1000
    counts = np.vstack([simulate(r, cfg["t_run_ms"] * ms, cfg["seed_base"] + i)
                        for i in range(cfg["n_run"])])             # (n_run, 21)
    iso_trial_means = counts.mean(axis=1) / t_run_s
    iso = commanded_deficit(iso_trial_means, r)
    iso_se = iso_trial_means.std(ddof=1) / np.sqrt(len(iso_trial_means))

    # long precision run
    pr_counts = simulate(r, cfg["precision_run_ms"] * ms, cfg["precision_seed"])
    pr_rate = pr_counts.sum() / (N * cfg["precision_run_ms"] / 1000)
    pr_se = np.sqrt(pr_counts.sum()) / (N * cfg["precision_run_ms"] / 1000)   # Poisson-ish SE

    p = r * dt_s
    theory_rate = r / (1 + p)
    theory_pct = 100 * p / (1 + p)

    ref_df = pd.read_parquet(SHIU / "results" / "example" / REFERENCE[r])
    ref_trial_means = per_trial_rates(ref_df, sugar, 30, 1.0).mean(axis=0)
    ref = commanded_deficit(ref_trial_means, r)
    w = welch_compare(iso_trial_means, ref_trial_means)

    print(f"--- {r} Hz commanded")
    print(f"  theory (1 dead step per spike): {theory_rate:.3f} Hz  deficit {theory_pct:.3f}%")
    print(f"  isolated, 30 trials:            {iso['mean_hz']:.3f} ± {iso_se:.3f} Hz (SE)  deficit {iso['deficit_pct']:.3f}%")
    print(f"  isolated, 100 s precision run:  {pr_rate:.3f} ± {pr_se:.3f} Hz  deficit {100 * (r - pr_rate) / r:.3f}%"
          f"  (theory within {abs(pr_rate - theory_rate) / pr_se:.2f} SE)")
    print(f"  Shiu full-brain reference:      {ref['mean_hz']:.3f} Hz  deficit {ref['deficit_pct']:.3f}%")
    print(f"  isolated − reference = {w['diff']:+.3f} Hz, SE {w['se']:.3f}, z = {w['z']:+.2f}  "
          f"→ {'no detectable difference' if w['pass'] else 'DIFFERENT (|z| ≥ 3)'}")
    results[r] = {
        "theory": {"p": p, "rate_hz": theory_rate, "deficit_pct": theory_pct},
        "isolated_30_trials": {**iso, "se_hz": float(iso_se), "per_trial_mean_hz": iso_trial_means.tolist()},
        "isolated_precision": {"t_s": cfg["precision_run_ms"] / 1000, "rate_hz": float(pr_rate),
                               "se_hz": float(pr_se), "deficit_pct": 100 * (r - pr_rate) / r,
                               "z_vs_theory": float((pr_rate - theory_rate) / pr_se)},
        "reference_full_brain": {**ref, "file": REFERENCE[r]},
        "isolated_vs_reference_welch": w,
    }

out = REPO / "results" / "diagnostics" / "isolated_grn.json"
write_provenance(RUN, out, {"config": cfg, "dt_s": dt_s, "model_py_path": shiu_model.__file__,
                            "results": {str(k): v for k, v in results.items()}})
print(f"\nWritten: {out.relative_to(REPO)}")
