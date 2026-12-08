"""Thin wrapper around Shiu's run_trial that seeds every trial and writes provenance (Prompt 01, Phase 4).

Why not Shiu's run_exp: it cannot take per-trial seeds (Phase 0 finding). We call his unmodified
`run_trial` once per trial after `brian2.seed(seed_base + trial)`. Everything else (network
construction, Poisson input, simulation) is Shiu's code.

- Each trial runs in a fresh Python process (propofly.trial_worker), at most n_proc at a time.
  See trial_worker.py for why (Brian recompiles in reused processes).
- Each finished trial is saved at once (atomic write) to results/raw/checkpoints/<exp>/; a rerun of
  the same experiment at the same commit resumes from the saved trials, so a crash loses at most
  the trials that were in flight.
- Params: deep copy of Shiu's default_params; r_poi, n_run and t_run always set explicitly.
- Code generation: forced to 'cython' in every trial. Shiu leaves Brian's default 'auto', which
  would silently fall back to numpy if compilation failed; 'cython' raises instead.
- Root ID <-> index conversion only through ids.IdMap (rule 4).
- Experiment name = f"{label}__{hash[:10]}", hash over every param, the connectome version, the
  submodule commit, the seeds and the stimulated IDs (rule 8). Existing outputs are never overwritten.
- Spikes -> results/raw/<exp>.parquet (gitignored), in Shiu's format (t [s], trial, flywire_id, exp_name).
- Provenance JSON via provenance.py (rules 9 and 11).
"""
import copy
import hashlib
import json
import os
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import numpy as np
import pandas as pd

from .data import REPO, SHIU, connectome_paths
from .ids import IdMap, load_neuron_ids
from .provenance import git_state, start_run, write_provenance
from .readout import per_trial_rate, per_trial_rates, summary

MN9_KEY, STIM_KEY = "mn9", "sugar_grn_right"
RAW_DIR = REPO / "results" / "raw"


def import_shiu_model():
    if str(SHIU) not in sys.path:
        sys.path.insert(0, str(SHIU))
    import model
    path = Path(model.__file__).resolve()
    if path != (SHIU / "model.py").resolve():
        raise ImportError(f"model.py imported from {path}, not from the pinned submodule")
    return model


def build_params(r_poi_hz, n_run, t_run_ms):
    """Deep copy of Shiu's default_params with the run-specific values set explicitly."""
    from brian2 import Hz, ms
    model = import_shiu_model()
    params = copy.deepcopy(model.default_params)
    params["r_poi"] = r_poi_hz * Hz
    params["n_run"] = int(n_run)
    params["t_run"] = t_run_ms * ms
    return params


def params_as_text(params):
    return {k: str(v) for k, v in sorted(params.items())}


def check_perturbation(pert):
    """None (Shiu's unmodified run_trial) or {"mask": ..., "k": ..., "mask_seed": ...}, all explicit."""
    if pert is None:
        return None
    from .perturb import MASKS
    if set(pert) != {"mask", "k", "mask_seed"}:
        raise ValueError(f"perturbation needs exactly mask, k, mask_seed; got {sorted(pert)}")
    if pert["mask"] not in MASKS:
        raise ValueError(f"unknown mask {pert['mask']!r}")
    if (pert["mask"] == "random_edge") != (pert["mask_seed"] is not None):
        raise ValueError("random_edge needs a mask_seed; inhibitory must have mask_seed None")
    return {"mask": pert["mask"], "k": float(pert["k"]),
            "mask_seed": None if pert["mask_seed"] is None else int(pert["mask_seed"])}


def experiment_name(label, params, connectome, submodule_commit, seeds, stim_ids, perturbation=None):
    d = {"params": params_as_text(params), "connectome": connectome,
         "submodule_commit": submodule_commit, "seeds": [int(s) for s in seeds],
         "stim_ids": [str(int(i)) for i in stim_ids]}
    if perturbation is not None:     # absent for unperturbed runs, so Gate 1 names are unchanged
        d["perturbation"] = check_perturbation(perturbation)
    blob = json.dumps(d, sort_keys=True)
    h = hashlib.sha256(blob.encode()).hexdigest()
    return f"{label}__{h[:10]}", h


def plan_experiment(*, label, r_poi_hz, n_run, t_run_ms, seed_base, connectome, prov_dir,
                    perturbation, raw_dir=RAW_DIR):
    """Everything about an experiment that is fixed before it runs, including its output paths
    (so a gate script can declare them before starting). Every argument is explicit (rule 7);
    perturbation=None means Shiu's unmodified run_trial (the Gate 1 path)."""
    perturbation = check_perturbation(perturbation)
    path_comp, path_con = connectome_paths(connectome)
    idmap = IdMap.from_completeness_csv(path_comp, connectome)
    neurons = load_neuron_ids(REPO / "config" / "neurons.yaml", connectome)
    stim_ids = neurons[STIM_KEY]
    exc = [int(i) for i in idmap.to_index(stim_ids)]              # raises if any ID is missing
    assert len(exc) == 21
    params = build_params(r_poi_hz, n_run, t_run_ms)
    seeds = [int(seed_base) + i for i in range(int(n_run))]
    sub_commit = git_state()["submodule_commit"]
    exp_name, param_hash = experiment_name(label, params, connectome, sub_commit, seeds, stim_ids,
                                           perturbation)
    return {
        "label": label, "exp_name": exp_name, "param_hash": param_hash,
        "r_poi_hz": r_poi_hz, "n_run": int(n_run), "t_run_ms": t_run_ms, "seed_base": int(seed_base),
        "connectome": connectome, "perturbation": perturbation, "seeds": seeds, "stim_ids": stim_ids, "exc": exc,
        "mn9_id": neurons[MN9_KEY], "params": params, "params_text": params_as_text(params),
        "path_comp": str(path_comp), "path_con": str(path_con), "submodule_commit": sub_commit,
        "raw_path": Path(raw_dir) / f"{exp_name}.parquet",
        "prov_path": Path(prov_dir) / f"{exp_name}.provenance.json",
        "ckpt_dir": Path(raw_dir) / "checkpoints" / exp_name,
        "_idmap": idmap,
    }


def _worker_env():
    env = dict(os.environ)
    env["PYTHONPATH"] = os.pathsep.join([str(REPO / "src"), str(SHIU), env.get("PYTHONPATH", "")])
    return env


def run_trial_in_fresh_process(plan, trial, out_path, repo_commit):
    """Run one trial in a new Python process; returns the loaded checkpoint."""
    from .trial_worker import load_checkpoint
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    spec = {k: plan[k] for k in ("exp_name", "param_hash", "r_poi_hz", "n_run", "t_run_ms",
                                 "exc", "params_text", "path_comp", "path_con", "perturbation")}
    spec.update(trial=int(trial), seed=plan["seeds"][trial], repo_commit=repo_commit)
    spec_path = out_path.with_suffix(".spec.json")
    spec_path.write_text(json.dumps(spec, indent=1))
    log_path = out_path.with_suffix(".log")
    t0 = time.perf_counter()
    with open(log_path, "w") as log:
        rc = subprocess.run([sys.executable, "-m", "propofly.trial_worker", str(spec_path), str(out_path)],
                            env=_worker_env(), stdout=log, stderr=subprocess.STDOUT, cwd=REPO).returncode
    if rc != 0:
        tail = "".join(log_path.read_text().splitlines(keepends=True)[-30:])
        raise RuntimeError(f"trial {trial} of {plan['exp_name']} failed (exit {rc}); log {log_path}:\n{tail}")
    res = load_checkpoint(out_path)
    res["meta"]["parent_wall_s"] = time.perf_counter() - t0
    return res


def _checkpoint_ok(res, plan, trial, repo_commit):
    m = res["meta"]
    return (m["trial"] == trial and m["seed"] == plan["seeds"][trial]
            and m["param_hash"] == plan["param_hash"] and m["repo_commit"] == repo_commit)


def run_trials(plan, n_proc, repo_commit, log=print):
    """All trials of a plan, at most n_proc fresh processes at a time, resuming saved trials."""
    from .trial_worker import load_checkpoint
    ckpt = plan["ckpt_dir"]
    results, todo = {}, []
    for i in range(plan["n_run"]):
        p = ckpt / f"trial_{i:03d}.npz"
        if p.exists():
            res = load_checkpoint(p)
            if not _checkpoint_ok(res, plan, i, repo_commit):
                raise RuntimeError(f"{p} belongs to a different run (seed/params/commit); remove it deliberately")
            results[i] = res
        else:
            todo.append(i)
    if results:
        log(f"    resuming: {len(results)} trial(s) already saved, {len(todo)} to run")
    t0, done = time.perf_counter(), 0
    with ThreadPoolExecutor(max_workers=n_proc) as pool:
        futs = {pool.submit(run_trial_in_fresh_process, plan, i, ckpt / f"trial_{i:03d}.npz", repo_commit): i
                for i in todo}
        for f in as_completed(futs):
            i = futs[f]
            res = f.result()          # re-raises a worker failure
            results[i] = res
            done += 1
            el = time.perf_counter() - t0
            eta = el / done * (len(todo) - done)
            m = res["meta"]
            log(f"    trial {i:2d} saved: sim {m['sim_wall_s']:.0f} s, process {m['parent_wall_s']:.0f} s, "
                f"peak {m['peak_rss_mb']:.0f} MB, spikes {len(res['t'])}; "
                f"{done}/{len(todo)} done, ETA {eta / 60:.1f} min")
    return [results[i] for i in range(plan["n_run"])]


def _to_dataframe(trials, idmap, exp_name):
    idx = np.concatenate([r["idx"] for r in trials]) if trials else np.array([], dtype=np.int64)
    df = pd.DataFrame({
        "t": np.concatenate([r["t"] for r in trials]),
        "trial": np.concatenate([np.full(len(r["t"]), r["meta"]["trial"], dtype=np.int64) for r in trials]),
        "flywire_id": idmap.to_id(idx),
        "exp_name": exp_name,
    })
    assert df["flywire_id"].dtype == np.int64 and df["trial"].dtype == np.int64
    return df


def _one_condition(trials):
    """The per-condition weight log (identical in every trial, checked)."""
    conds = [r["meta"].get("condition") for r in trials]
    if any(c != conds[0] for c in conds):
        raise RuntimeError("condition log differs between trials of one experiment")
    return conds[0]


def same_spikes(a, b):
    """Identical spike trains: same (neuron, time) pairs, compared exactly after a stable sort."""
    oa, ob = np.lexsort((a["t"], a["idx"])), np.lexsort((b["t"], b["idx"]))
    return (len(oa) == len(ob) and np.array_equal(a["idx"][oa], b["idx"][ob])
            and np.array_equal(a["t"][oa], b["t"][ob]))


def run_experiment(plan, *, n_proc, gate, script, declared_outputs, determinism_check=False, log=print):
    """Run one planned experiment and write its raw spikes and provenance."""
    run = start_run(script, gate=gate, declared_outputs=declared_outputs)
    repo_commit = run["git_at_start"]["repo_commit"]
    if run["git_at_start"]["submodule_commit"] != plan["submodule_commit"]:
        raise RuntimeError("submodule commit changed since the experiment was planned")
    raw_path, prov_path = plan["raw_path"], plan["prov_path"]
    for p in (raw_path, prov_path):
        if p.exists():
            raise FileExistsError(f"{p} exists; refusing to overwrite (rule 8). Delete it deliberately to rerun.")

    log(f">>> {plan['exp_name']}: {plan['r_poi_hz']} Hz, {plan['n_run']} trials x {plan['t_run_ms']} ms, "
        f"n_proc={n_proc}, gate={gate}, commit {repo_commit[:7]}")
    t0 = time.perf_counter()
    trials = run_trials(plan, n_proc, repo_commit, log=log)
    wall = time.perf_counter() - t0

    determinism = None
    if determinism_check:   # trial 0 again, same seed, in another fresh process: must be identical
        again = run_trial_in_fresh_process(plan, 0, plan["ckpt_dir"] / "determinism_trial_000.npz", repo_commit)
        determinism = {"trial": 0, "seed": plan["seeds"][0], "identical": same_spikes(trials[0], again)}
        log(f"    determinism (trial 0 rerun, same seed): identical = {determinism['identical']}")

    df = _to_dataframe(trials, plan["_idmap"], plan["exp_name"])
    raw_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(raw_path, compression="brotli")

    t_run_s = plan["t_run_ms"] / 1000
    mn9_r = per_trial_rate(df, plan["mn9_id"], plan["n_run"], t_run_s)
    grn_r = per_trial_rates(df, plan["stim_ids"], plan["n_run"], t_run_s).mean(axis=0)
    per_trial = [{**{k: r["meta"][k] for k in ("trial", "seed", "sim_wall_s", "process_wall_s",
                                               "parent_wall_s", "peak_rss_mb", "pid")},
                  "n_spikes": int(len(r["t"]))} for r in trials]
    record = write_provenance(run, prov_path, {
        "exp_name": plan["exp_name"], "label": plan["label"], "param_hash": plan["param_hash"],
        "connectome": plan["connectome"], "params": plan["params_text"],
        "r_poi_hz": plan["r_poi_hz"], "n_run": plan["n_run"], "t_run_ms": plan["t_run_ms"],
        "seed_base": plan["seed_base"], "seeds_per_trial": plan["seeds"], "n_proc": n_proc,
        "runner": "fresh Python process per trial (propofly.trial_worker)", "codegen_target": "cython",
        "perturbation": plan["perturbation"], "condition": _one_condition(trials),
        "stimulated_ids": [str(int(i)) for i in plan["stim_ids"]], "stimulated_brian_indices": plan["exc"],
        "model_py_path": str((SHIU / "model.py").resolve()),
        "raw_spikes": {"path": str(raw_path.relative_to(REPO)), "n_spikes": int(len(df)),
                       "sha256": hashlib.sha256(raw_path.read_bytes()).hexdigest()},
        "checkpoint_dir": str(plan["ckpt_dir"].relative_to(REPO)),
        "total_wall_s": wall,
        "per_trial": per_trial,
        "max_worker_peak_rss_mb": max(t["peak_rss_mb"] for t in per_trial),
        "determinism_check": determinism,
        "summary": {"mn9": {**summary(mn9_r), "per_trial_hz": mn9_r.tolist()},
                    "sugar_grn_per_trial_mean_hz": grn_r.tolist(),
                    "sugar_grn_mean_hz": float(grn_r.mean())},
    })
    return record
