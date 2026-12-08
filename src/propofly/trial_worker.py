"""One trial in a fresh Python process (Prompt 01, Phase 4).

    python -m propofly.trial_worker <spec.json> <out.npz>

Why a fresh process per trial: Brian gives every new object a numbered name (poissoninput_21,
default_neurons_subgroup_42, ...) that is baked into the generated code. Calling Shiu's run_trial
repeatedly in one process (as a reused joblib worker does) therefore produces "new" code every
trial and recompiles it (~17-20 s per trial in the isolated-GRN diagnostic). A fresh process
starts the name counters from zero, so every trial uses identical names and hits Brian's disk
cache after the first compile. Shiu's code is not modified. Equivalence with the reused-worker
runner (identical spikes for identical seeds) is checked by scripts/check_runner_equivalence.py.

The spec is written by propofly.run; the worker rebuilds the params itself from Shiu's
default_params and refuses to run if they differ from what the parent planned.
The output is written atomically (temp file + rename), so a crash never leaves a partial trial.
"""
import json
import os
import resource
import sys
import time
from pathlib import Path

import numpy as np


def run_one(spec):
    import brian2

    from .run import build_params, import_shiu_model, params_as_text

    brian2.prefs.codegen.target = "cython"   # raise instead of silently falling back to numpy
    model = import_shiu_model()
    params = build_params(spec["r_poi_hz"], spec["n_run"], spec["t_run_ms"])
    if params_as_text(params) != spec["params_text"]:
        raise RuntimeError("params rebuilt in the worker differ from the planned params")
    t0 = time.perf_counter()
    brian2.seed(int(spec["seed"]))
    spk = model.run_trial(list(spec["exc"]), [], [], spec["path_comp"], spec["path_con"], params)
    wall = time.perf_counter() - t0
    idx = [np.full(len(t), int(i), dtype=np.int64) for i, t in spk.items()]
    ts = [np.asarray(t / brian2.second, dtype=np.float64) for t in spk.values()]
    return {
        "idx": np.concatenate(idx) if idx else np.array([], dtype=np.int64),
        "t": np.concatenate(ts) if ts else np.array([], dtype=np.float64),
        "meta": {"trial": int(spec["trial"]), "seed": int(spec["seed"]),
                 "param_hash": spec["param_hash"], "repo_commit": spec["repo_commit"],
                 "exp_name": spec["exp_name"], "sim_wall_s": wall,
                 "peak_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20,  # macOS: bytes
                 "pid": os.getpid()},
    }


def save_checkpoint(path, res):
    path = Path(path)
    tmp = path.with_name(path.name + ".tmp.npz")
    np.savez(tmp, idx=res["idx"], t=res["t"], meta=np.array(json.dumps(res["meta"])))
    os.replace(tmp, path)


def load_checkpoint(path):
    with np.load(path, allow_pickle=False) as z:
        return {"idx": z["idx"].astype(np.int64, copy=False), "t": z["t"],
                "meta": json.loads(str(z["meta"]))}


def main(argv):
    spec_path, out_path = argv
    t_start = time.perf_counter()
    spec = json.loads(Path(spec_path).read_text())
    res = run_one(spec)
    res["meta"]["process_wall_s"] = time.perf_counter() - t_start   # incl. imports + data load
    save_checkpoint(out_path, res)


if __name__ == "__main__":
    main(sys.argv[1:])
