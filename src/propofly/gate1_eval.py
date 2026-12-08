"""Gate 1 evaluation (Prompt 01, Phase 4 steps 4-5). No simulation; reads the two full runs.

Criteria (expected.GATE1; stimulus criterion changed 2026-12-07 before any data):
  1. MN9: |ours - reference| < 3 x Welch SE, at 100 and 200 Hz
  2. sugar GRN per-trial mean rate: same Welch test vs reference, at 100 and 200 Hz
     (deficit vs commanded reported for information only)
  3. MN9 trial-to-trial SD > 0 in our runs (seeds really differ)
  4. submodule clean (now, and recorded clean in both runs' provenance)
  + both runs are gate runs from a clean tree (CLAUDE.md rule 11), raw spike files match their hashes.
"""
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from . import expected
from .data import REPO, SHIU
from .gate import commanded_deficit, welch_compare
from .ids import load_neuron_ids
from .provenance import start_run, write_provenance
from .readout import per_trial_rate, per_trial_rates

REFERENCE = {100: "sugarR_100Hz.parquet", 200: "sugarR.parquet"}


def output_paths(out_dir):
    out_dir = Path(out_dir)
    return {"csv": out_dir / "gate1_summary.csv", "png": out_dir / "gate1_mn9_per_trial.png",
            "md": out_dir / "gate1_report.md", "prov": out_dir / "gate1.provenance.json"}


def evaluate(prov_paths, cfg):
    """prov_paths: {rate_hz: provenance JSON of our full run}. Returns (summary df, pass, details)."""
    ids = load_neuron_ids(REPO / "config" / "neurons.yaml", cfg["connectome"])
    n_run, t_run_s = cfg["n_run"], cfg["t_run_ms"] / 1000
    rows, details = [], {}
    for r in cfg["r_poi_hz"]:
        prov_path = Path(prov_paths[r])
        prov = json.loads(prov_path.read_text())
        if prov["r_poi_hz"] != r or prov["n_run"] != n_run or prov["t_run_ms"] != cfg["t_run_ms"]:
            raise ValueError(f"{prov_path.name} does not match config/baseline.yaml for {r} Hz")
        raw = REPO / prov["raw_spikes"]["path"]
        raw_ok = hashlib.sha256(raw.read_bytes()).hexdigest() == prov["raw_spikes"]["sha256"]
        ours = pd.read_parquet(raw)
        ref = pd.read_parquet(SHIU / "results" / "example" / REFERENCE[r])

        mn9_o = per_trial_rate(ours, ids["mn9"], n_run, t_run_s)
        mn9_r = per_trial_rate(ref, ids["mn9"], expected.GOLDEN_N_RUN, expected.GOLDEN_T_RUN_S)
        grn_o = per_trial_rates(ours, ids["sugar_grn_right"], n_run, t_run_s).mean(axis=0)
        grn_r = per_trial_rates(ref, ids["sugar_grn_right"], expected.GOLDEN_N_RUN,
                                expected.GOLDEN_T_RUN_S).mean(axis=0)
        w_mn9, w_grn = welch_compare(mn9_o, mn9_r), welch_compare(grn_o, grn_r)
        d_o, d_r = commanded_deficit(grn_o, r), commanded_deficit(grn_r, r)
        details[r] = {"run": prov_path.name, "mn9_ours": mn9_o, "mn9_ref": mn9_r,
                      "grn_ours": grn_o, "grn_ref": grn_r, "welch_mn9": w_mn9, "welch_grn": w_grn,
                      "deficit_ours": d_o, "deficit_ref": d_r}

        def row(criterion, ok, ours_v, ref_v, detail):
            rows.append({"rate_hz": r, "criterion": criterion, "pass": "" if ok is None else bool(ok),
                         "ours": ours_v, "reference": ref_v, "detail": detail})

        row("MN9 Welch |diff| < 3 SE", w_mn9["pass"], round(w_mn9["ours_mean"], 3),
            round(w_mn9["ref_mean"], 3),
            f"diff {w_mn9['diff']:+.3f} Hz, SE {w_mn9['se']:.3f}, z {w_mn9['z']:+.2f}")
        row("sugar GRN Welch |diff| < 3 SE", w_grn["pass"], round(w_grn["ours_mean"], 3),
            round(w_grn["ref_mean"], 3),
            f"diff {w_grn['diff']:+.3f} Hz, SE {w_grn['se']:.3f}, z {w_grn['z']:+.2f}")
        row("MN9 trial SD > 0", mn9_o.std(ddof=0) > expected.GATE1["mn9_trial_sd_must_exceed"],
            round(float(mn9_o.std(ddof=0)), 3), round(float(mn9_r.std(ddof=0)), 3), "population SD (ddof=0)")
        row("run is a clean-tree gate run", prov["gate"] and prov["tree_state"] == "clean",
            prov["tree_state"], "", f"{prov_path.name}, commit {prov['git_at_start']['repo_commit'][:7]}")
        row("raw spikes match recorded sha256", raw_ok, prov["raw_spikes"]["n_spikes"], "",
            str(raw.relative_to(REPO)))
        row("submodule clean during run",
            prov["git_at_start"]["submodule_clean"] and prov["git_at_write"]["submodule_clean"],
            prov["git_at_start"]["submodule_commit"][:7], "", "")
        row("INFO: GRN deficit vs commanded (%)", None, round(d_o["deficit_pct"], 3),
            round(d_r["deficit_pct"], 3), "information only, not a criterion")

    sub_clean = subprocess.run(["git", "-C", str(SHIU), "status", "--porcelain"], capture_output=True,
                               text=True, check=True).stdout == ""
    rows.append({"rate_hz": "", "criterion": "submodule clean now", "pass": sub_clean, "ours": "",
                 "reference": "", "detail": "git -C external/Drosophila_brain_model status --porcelain"})
    df = pd.DataFrame(rows)
    crit = df[df["pass"] != ""]
    return df, bool(crit["pass"].astype(bool).all()), details


def plot(details, cfg, png_path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    BLUE, ORANGE, TEXT, MUTED, GRID = "#257de0", "#f47230", "#1f1f1f", "#6b6b6b", "#e6e6e6"
    rates = cfg["r_poi_hz"]
    fig, ax = plt.subplots(figsize=(6.4, 4.2), dpi=200)
    rng = np.random.default_rng(0)   # horizontal jitter only
    for gi, r in enumerate(rates):
        for si, (vals, color, marker, name) in enumerate(
                [(details[r]["mn9_ours"], BLUE, "o", "Ours"),
                 (details[r]["mn9_ref"], ORANGE, "^", "Shiu et al. reference")]):
            x0 = gi + (-0.17 if si == 0 else 0.17)
            x = x0 + rng.uniform(-0.07, 0.07, len(vals))
            ax.scatter(x, vals, s=30, marker=marker, color=color, edgecolor="white", linewidth=0.8,
                       label=name if gi == 0 else None, zorder=3)
            m = vals.mean()
            ax.plot([x0 - 0.12, x0 + 0.12], [m, m], color=TEXT, linewidth=2, solid_capstyle="round", zorder=4)
            ax.annotate(f"{m:.1f}", (x0 + 0.13, m), va="center", fontsize=8, color=TEXT)
    ax.set_xticks(range(len(rates)))
    ax.set_xticklabels([f"{r} Hz sugar GRN input" for r in rates], color=TEXT)
    ax.set_ylabel("MN9 firing rate per trial (Hz)", color=TEXT)
    ax.set_title(f"MN9 per trial, v630, {cfg['n_run']} trials × {cfg['t_run_ms'] / 1000:g} s each (bar = mean)",
                 fontsize=10, color=TEXT, loc="left")
    ax.set_xlim(-0.6, len(rates) - 0.4)
    ax.grid(axis="y", color=GRID, linewidth=0.8, zorder=0)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(MUTED)
    ax.tick_params(colors=MUTED)
    ax.legend(frameon=False, loc="upper left", fontsize=8, labelcolor=TEXT)
    fig.tight_layout()
    fig.savefig(png_path)
    plt.close(fig)


def report_markdown(df, gate_pass, details, cfg):
    lines = [f"# Gate 1: baseline reproduction — {'PASS' if gate_pass else 'FAIL'}", "",
             f"Our v630 runs ({cfg['n_run']} trials × {cfg['t_run_ms']} ms, seeds {cfg['seed_base']}+i) vs "
             "Shiu's shipped outputs. Pass rule: |ours − reference| < 3 × Welch SE (ddof=1).", ""]
    for r, d in details.items():
        wm, wg = d["welch_mn9"], d["welch_grn"]
        lines += [f"## {r} Hz sugar GRN input", "",
                  "| | ours | reference | diff | SE | z | pass |", "|---|---|---|---|---|---|---|",
                  f"| MN9 (Hz) | {wm['ours_mean']:.2f} ± {d['mn9_ours'].std(ddof=0):.2f} SD | "
                  f"{wm['ref_mean']:.2f} ± {d['mn9_ref'].std(ddof=0):.2f} SD | {wm['diff']:+.2f} | {wm['se']:.2f} | "
                  f"{wm['z']:+.2f} | {'yes' if wm['pass'] else 'NO'} |",
                  f"| sugar GRN mean (Hz) | {wg['ours_mean']:.2f} | {wg['ref_mean']:.2f} | {wg['diff']:+.2f} | "
                  f"{wg['se']:.2f} | {wg['z']:+.2f} | {'yes' if wg['pass'] else 'NO'} |", "",
                  f"GRN deficit vs commanded (information only): ours {d['deficit_ours']['deficit_pct']:.2f}%, "
                  f"reference {d['deficit_ref']['deficit_pct']:.2f}%.", ""]
    lines += ["## All criteria", "", "| rate | criterion | pass | ours | reference | detail |",
              "|---|---|---|---|---|---|"]
    for _, row in df.iterrows():
        lines.append(f"| {row['rate_hz']} | {row['criterion']} | {row['pass']} | {row['ours']} | "
                     f"{row['reference']} | {row['detail']} |")
    return "\n".join(lines) + "\n"


def run_gate1(prov_paths, cfg, declared_outputs, *, script, out_dir):
    """Gate run: evaluate, write the four outputs (all must be in declared_outputs), provenance last."""
    run = start_run(script, gate=True, declared_outputs=declared_outputs)
    out_dir = Path(out_dir)
    paths = output_paths(out_dir)
    df, gate_pass, details = evaluate(prov_paths, cfg)
    out_dir.mkdir(parents=True, exist_ok=True)
    df.to_csv(paths["csv"], index=False)
    plot(details, cfg, paths["png"])
    paths["md"].write_text(report_markdown(df, gate_pass, details, cfg))
    write_provenance(run, paths["prov"], {
        "gate_pass": gate_pass, "criteria": expected.GATE1,
        "runs": {str(r): Path(p).name for r, p in prov_paths.items()},
        "outputs": {k: str(v.relative_to(REPO)) for k, v in paths.items()}})
    return df, gate_pass
