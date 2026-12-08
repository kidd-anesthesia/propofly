"""Prompt 02, Phase 1: full-brain identity check (validity criterion V1). The ONLY full-brain run of
Phase 1; no k != 1 is run on the full connectome.

k = 1 through the perturbation worker (inhibitory mask, override step in place), 100 Hz, trials 0-4
with the Gate 1 seeds, one fresh process at a time (single-worker memory figure). Spikes must be
BIT-IDENTICAL to the Gate 1 raw spikes for those trials.

    conda run -n propofly python scripts/check_perturb_identity.py
"""
import hashlib
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from propofly.brian_cache import cache_stats  # noqa: E402
from propofly.provenance import declare_outputs, start_run, write_provenance  # noqa: E402
from propofly.run import plan_experiment, run_trial_in_fresh_process, same_spikes  # noqa: E402

OUT = REPO / "results" / "stage2" / "phase1_identity_check.json"
SCRIPT = "scripts/check_perturb_identity.py"
TRIALS = range(5)
RATE = 100


def main():
    run = start_run(SCRIPT, gate=True, declared_outputs=declare_outputs([OUT]))
    cfg = yaml.safe_load((REPO / "config" / "baseline.yaml").read_text())
    gate1_prov = json.loads(next((REPO / "results" / "baseline").glob(f"sugarR_{RATE}Hz__*.provenance.json")).read_text())
    raw = REPO / gate1_prov["raw_spikes"]["path"]
    if hashlib.sha256(raw.read_bytes()).hexdigest() != gate1_prov["raw_spikes"]["sha256"]:
        sys.exit(f"Gate 1 raw spikes {raw} do not match their recorded sha256")
    plan = plan_experiment(label=f"identity_k1_sugarR_{RATE}Hz", r_poi_hz=RATE, n_run=cfg["n_run"],
                           t_run_ms=cfg["t_run_ms"], seed_base=cfg["seed_base"], connectome=cfg["connectome"],
                           perturbation={"mask": "inhibitory", "k": 1.0, "mask_seed": None},
                           prov_dir=OUT.parent, raw_dir=REPO / "results" / "raw" / "stage2_identity")
    assert plan["seeds"][:5] == gate1_prov["seeds_per_trial"][:5]
    g1 = pd.read_parquet(raw)
    idmap = plan["_idmap"]
    cache0 = cache_stats()
    commit = run["git_at_start"]["repo_commit"]
    per_trial = []
    for i in TRIALS:
        res = run_trial_in_fresh_process(plan, i, plan["ckpt_dir"] / f"trial_{i:03d}.npz", commit)
        rows = g1[g1["trial"] == i]
        ref = {"idx": np.asarray(idmap.to_index(rows["flywire_id"].to_numpy()), dtype=np.int64),
               "t": rows["t"].to_numpy(dtype=np.float64)}
        m = res["meta"]
        ok = bool(same_spikes(res, ref))
        per_trial.append({"trial": i, "seed": m["seed"], "bit_identical": ok,
                          "n_spikes": int(len(res["t"])), "n_spikes_gate1": int(len(ref["t"])),
                          "peak_rss_mb": m["peak_rss_mb"], "sim_wall_s": m["sim_wall_s"],
                          "process_wall_s": m["parent_wall_s"]})
        print(f"trial {i}: identical={ok}, spikes {len(res['t'])} vs Gate 1 {len(ref['t'])}, "
              f"peak {m['peak_rss_mb']:.0f} MB, sim {m['sim_wall_s']:.1f} s", flush=True)
        cond = m["condition"]
    all_ok = all(t["bit_identical"] for t in per_trial)
    rec = write_provenance(run, OUT, {
        "question": "k = 1 via the perturbation worker is bit-identical to Gate 1 (trials 0-4, 100 Hz)",
        "all_bit_identical": all_ok, "gate1_run": gate1_prov["exp_name"], "plan": plan["exp_name"],
        "perturbation": plan["perturbation"], "condition_log": cond, "per_trial": per_trial,
        "max_peak_rss_mb_single_worker": max(t["peak_rss_mb"] for t in per_trial),
        "gate1_single_worker_peak_mb": 3063,
        "brian_cache": {"before": cache0, "after": cache_stats()}})
    print(f"\nALL BIT-IDENTICAL: {all_ok}; single-worker peak {rec['max_peak_rss_mb_single_worker']:.0f} MB; "
          f"tree_state={rec['tree_state']}")
    print(json.dumps(cond, indent=1))


if __name__ == "__main__":
    main()
