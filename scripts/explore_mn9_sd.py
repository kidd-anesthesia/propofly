"""EXPLORATORY, not a gate run: MN9 trial-to-trial SD at 200 Hz with 100 extra trials (new seeds).

Gate 1 found our MN9 SD at 200 Hz wider than the reference's (4.92 vs 3.15 Hz, 30 trials each;
the means agree). This asks whether that gap persists. Report only; nothing is changed by it.

    conda run -n propofly python scripts/explore_mn9_sd.py
"""
import json
import sys
from pathlib import Path

import numpy as np
import yaml
from scipy import stats

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from propofly import expected  # noqa: E402
from propofly.data import SHIU  # noqa: E402
from propofly.ids import load_neuron_ids  # noqa: E402
from propofly.provenance import declare_outputs, write_provenance, start_run  # noqa: E402
from propofly.readout import per_trial_rate  # noqa: E402
from propofly.run import plan_experiment, run_experiment  # noqa: E402

OUT = REPO / "results" / "exploratory"
REPORT, SUMMARY = OUT / "mn9_sd_200hz_report.md", OUT / "mn9_sd_200hz.json"
SCRIPT = "scripts/explore_mn9_sd.py"


def sd_ci(x, level=0.95):
    """Chi-square CI for an SD (assumes roughly normal per-trial rates), ddof=1."""
    n, s = len(x), np.std(x, ddof=1)
    lo = np.sqrt((n - 1) * s**2 / stats.chi2.ppf(1 - (1 - level) / 2, n - 1))
    hi = np.sqrt((n - 1) * s**2 / stats.chi2.ppf((1 - level) / 2, n - 1))
    return float(lo), float(hi)


def compare(ours, ref):
    """Two tests of 'same spread': F (variance ratio; sensitive to non-normality) and
    Brown-Forsythe (Levene with medians; robust). Two-sided p-values."""
    f = np.var(ours, ddof=1) / np.var(ref, ddof=1)
    d1, d2 = len(ours) - 1, len(ref) - 1
    p_f = 2 * min(stats.f.cdf(f, d1, d2), stats.f.sf(f, d1, d2))
    bf = stats.levene(ours, ref, center="median")
    return {"var_ratio": float(f), "p_F": float(p_f), "p_brown_forsythe": float(bf.pvalue)}


def describe(x):
    return {"n": int(len(x)), "mean": float(np.mean(x)), "sd_ddof0": float(np.std(x, ddof=0)),
            "sd_ddof1": float(np.std(x, ddof=1)), "sd_ci95_ddof1": sd_ci(x)}


def main():
    cfg = yaml.safe_load((REPO / "config" / "explore_mn9_sd_200hz.yaml").read_text())
    compute = yaml.safe_load((REPO / "config" / "compute.yaml").read_text())
    plan = plan_experiment(label="explore_sugarR_200Hz", r_poi_hz=cfg["r_poi_hz"], n_run=cfg["n_run"],
                           t_run_ms=cfg["t_run_ms"], seed_base=cfg["seed_base"],
                           connectome=cfg["connectome"], perturbation=None, prov_dir=OUT)
    declared = declare_outputs([plan["prov_path"], REPORT, SUMMARY])
    run = start_run(SCRIPT, gate=False, declared_outputs=declared)
    rec = run_experiment(plan, n_proc=compute["n_proc"], gate=False, script=SCRIPT,
                         declared_outputs=declared, log=lambda m: print(m, flush=True))
    new = np.asarray(rec["summary"]["mn9"]["per_trial_hz"])

    base = json.loads(next((REPO / "results" / "baseline").glob("sugarR_200Hz__*.provenance.json")).read_text())
    gate30 = np.asarray(base["summary"]["mn9"]["per_trial_hz"])
    import pandas as pd
    mn9 = load_neuron_ids(REPO / "config" / "neurons.yaml", cfg["connectome"])["mn9"]
    ref = per_trial_rate(pd.read_parquet(SHIU / "results" / "example" / "sugarR.parquet"), mn9,
                         expected.GOLDEN_N_RUN, expected.GOLDEN_T_RUN_S)
    all130 = np.concatenate([gate30, new])
    res = {"label": "EXPLORATORY (not a gate run)", "exp_name": rec["exp_name"],
           "seeds": f"{cfg['seed_base']}..{cfg['seed_base'] + cfg['n_run'] - 1}",
           "reference_30": describe(ref), "ours_gate_30": describe(gate30), "ours_new_100": describe(new),
           "ours_all_130": describe(all130),
           "new_100_vs_reference": compare(new, ref), "all_130_vs_reference": compare(all130, ref),
           "gate_30_vs_reference": compare(gate30, ref), "new_100_vs_gate_30": compare(new, gate30)}

    def row(name, d):
        lo, hi = d["sd_ci95_ddof1"]
        return f"| {name} | {d['n']} | {d['mean']:.2f} | {d['sd_ddof0']:.2f} | {d['sd_ddof1']:.2f} | {lo:.2f}–{hi:.2f} |"

    def crow(name, c):
        return f"| {name} | {c['var_ratio']:.2f} | {c['p_F']:.3g} | {c['p_brown_forsythe']:.3g} |"

    persists = res["new_100_vs_reference"]["p_brown_forsythe"] < 0.05
    REPORT.write_text("\n".join([
        "# EXPLORATORY — MN9 trial-to-trial SD at 200 Hz (not a gate run)", "",
        f"100 new trials at 200 Hz (seeds {res['seeds']}, not used before), v630, 1 s each, "
        f"n_proc {compute['n_proc']}. Report only; nothing was changed based on it.", "",
        "| set | n | mean MN9 (Hz) | SD ddof=0 | SD ddof=1 | 95% CI of SD |", "|---|---|---|---|---|---|",
        row("Shiu reference", res["reference_30"]), row("ours, Gate 1 run", res["ours_gate_30"]),
        row("ours, 100 new trials", res["ours_new_100"]), row("ours, all 130", res["ours_all_130"]), "",
        "Same spread? (variance ratio ours/reference; two-sided p; F assumes normality, "
        "Brown-Forsythe is robust)", "",
        "| comparison | variance ratio | p (F) | p (Brown-Forsythe) |", "|---|---|---|---|",
        crow("Gate 1 30 vs reference", res["gate_30_vs_reference"]),
        crow("new 100 vs reference", res["new_100_vs_reference"]),
        crow("all 130 vs reference", res["all_130_vs_reference"]),
        crow("new 100 vs our Gate 1 30", res["new_100_vs_gate_30"]), "",
        f"**Does the gap persist?** {'Yes' if persists else 'Not clearly'}: new 100 trials SD "
        f"{res['ours_new_100']['sd_ddof1']:.2f} Hz vs reference {res['reference_30']['sd_ddof1']:.2f} Hz "
        f"(Brown-Forsythe p = {res['new_100_vs_reference']['p_brown_forsythe']:.3g}). "
        "Caveat: the reference has only 30 trials, so its SD is itself uncertain (see its CI).", ""]))
    write_provenance(run, SUMMARY, res)
    print(REPORT.read_text())


if __name__ == "__main__":
    main()
