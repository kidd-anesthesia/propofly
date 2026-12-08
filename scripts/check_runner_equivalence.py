"""Is the fresh-process-per-trial runner identical to the reused-worker runner? (Phase 4, Adam step 4)

The first Phase 4 runner draft ran trials in a reused joblib (loky) worker. Brian then recompiles
code for every trial, because object names grow (poissoninput_21, ...). The replacement runs each
trial in a fresh Python process. It is accepted only if spikes are IDENTICAL for the same seeds.

  A. reused worker: joblib loky, n_jobs=1, the original draft's trial function, trials 0..K-1
  B. fresh process per trial: propofly.run.run_trial_in_fresh_process, same trials and seeds

Same params and seeds as the 100 Hz baseline (config/baseline.yaml). Exploratory (gate=False).
Also reports per-trial wall time and the Brian cache size before/after.

    conda run -n propofly python scripts/check_runner_equivalence.py --n-trials 3
"""
import argparse
import resource
import sys
import time
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from propofly.brian_cache import cache_stats  # noqa: E402
from propofly.provenance import declare_outputs, start_run, write_provenance  # noqa: E402
from propofly.run import import_shiu_model, plan_experiment, run_trial_in_fresh_process, same_spikes  # noqa: E402

OUT = REPO / "results" / "runner_check" / "runner_equivalence.json"


def reused_worker_trial(exc, path_comp, path_con, params, seed, trial_index):
    """The original draft's trial function (runs inside a reused loky worker)."""
    import os
    import brian2
    brian2.prefs.codegen.target = "cython"
    model = import_shiu_model()
    t0 = time.perf_counter()
    brian2.seed(int(seed))
    spk = model.run_trial(exc, [], [], str(path_comp), str(path_con), params)
    wall = time.perf_counter() - t0
    idx = [np.full(len(t), int(i), dtype=np.int64) for i, t in spk.items()]
    ts = [np.asarray(t / brian2.second, dtype=np.float64) for t in spk.values()]
    return {"idx": np.concatenate(idx), "t": np.concatenate(ts),
            "meta": {"trial": trial_index, "seed": int(seed), "sim_wall_s": wall, "pid": os.getpid(),
                     "peak_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n-trials", type=int, required=True)
    args = ap.parse_args()
    run = start_run("scripts/check_runner_equivalence.py", gate=False,
                    declared_outputs=declare_outputs([OUT]))
    cfg = yaml.safe_load((REPO / "config" / "baseline.yaml").read_text())
    rate = cfg["r_poi_hz"][0]
    plan = plan_experiment(label=f"equivcheck_sugarR_{rate}Hz", r_poi_hz=rate, n_run=cfg["n_run"],
                           t_run_ms=cfg["t_run_ms"], seed_base=cfg["seed_base"],
                           connectome=cfg["connectome"], perturbation=None, prov_dir=OUT.parent,
                           raw_dir=REPO / "results" / "raw" / "runner_check")
    k = args.n_trials
    cache0 = cache_stats()
    print(f"Brian cache before: {cache0}", flush=True)

    # Order does not favour either runner: both read the same disk cache, and the reused worker's
    # object names grow past anything a fresh process uses, so it recompiles from trial 2 on anyway.
    print(f"B. fresh process per trial, {k} trials", flush=True)
    b = []
    for i in range(k):
        res = run_trial_in_fresh_process(plan, i, plan["ckpt_dir"] / f"fresh_trial_{i:03d}.npz",
                                         run["git_at_start"]["repo_commit"])
        m = res["meta"]
        print(f"   trial {i}: sim {m['sim_wall_s']:.1f} s, process {m['parent_wall_s']:.1f} s, "
              f"peak {m['peak_rss_mb']:.0f} MB, pid {m['pid']}, spikes {len(res['t'])}", flush=True)
        b.append(res)
    cache_b = cache_stats()

    print(f"A. reused loky worker (n_jobs=1), {k} trials", flush=True)
    import os
    from joblib import Parallel, delayed
    from propofly.run import _worker_env
    os.environ.update({"PYTHONPATH": _worker_env()["PYTHONPATH"]})
    t0 = time.perf_counter()
    a = Parallel(n_jobs=1, backend="loky")(
        delayed(reused_worker_trial)(plan["exc"], plan["path_comp"], plan["path_con"], plan["params"],
                                     plan["seeds"][i], i) for i in range(k))
    wall_a = time.perf_counter() - t0
    for r in a:
        m = r["meta"]
        print(f"   trial {m['trial']}: sim {m['sim_wall_s']:.1f} s, peak {m['peak_rss_mb']:.0f} MB, "
              f"pid {m['pid']}, spikes {len(r['t'])}", flush=True)
    cache_a = cache_stats()

    per_trial = []
    for i in range(k):
        per_trial.append({"trial": i, "seed": plan["seeds"][i], "identical": bool(same_spikes(a[i], b[i])),
                          "n_spikes_reused": int(len(a[i]["t"])), "n_spikes_fresh": int(len(b[i]["t"])),
                          "sim_wall_s_reused": a[i]["meta"]["sim_wall_s"],
                          "sim_wall_s_fresh": b[i]["meta"]["sim_wall_s"],
                          "process_wall_s_fresh": b[i]["meta"]["parent_wall_s"],
                          "peak_rss_mb_reused_worker": a[i]["meta"]["peak_rss_mb"],
                          "peak_rss_mb_fresh": b[i]["meta"]["peak_rss_mb"]})
    all_identical = all(t["identical"] for t in per_trial)
    reused_pids = sorted({r["meta"]["pid"] for r in a})
    rec = write_provenance(run, OUT, {
        "question": "fresh-process runner gives identical spikes to the reused-worker runner, same seeds",
        "exp_plan": plan["exp_name"], "r_poi_hz": rate, "seeds": plan["seeds"][:k],
        "all_identical": all_identical, "per_trial": per_trial,
        "reused_worker_pids": reused_pids, "reused_total_wall_s": wall_a,
        "brian_cache": {"before": cache0, "after_fresh": cache_b, "after_reused": cache_a},
    })
    print(f"\nALL IDENTICAL: {all_identical}  (reused-worker pids {reused_pids})")
    for t in per_trial:
        print(t)
    print(f"Brian cache: before {cache0}, after B {cache_b}, after A {cache_a}")
    print(f"tree_state={rec['tree_state']}")


if __name__ == "__main__":
    main()
