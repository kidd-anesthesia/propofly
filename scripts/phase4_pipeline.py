"""Phase 4 in one unattended process (Adam, 2026-12-08, step 5):

  1. pilot: 100 Hz, 5 trials, 1 worker (exploratory; measures per-worker peak memory and time;
     determinism check = trial 0 rerun with the same seed)
  2. n_proc = min(config/compute.yaml, 4 performance cores, floor(12 GiB / measured per-worker peak))
     if that is < 1, STOP and write why
  3. full 30-trial runs at 100 and 200 Hz (gate runs, clean committed tree)
  4. Gate 1 evaluation
  Any error -> STOP, write why to logs/phase4_STOPPED.md. No parameter is ever changed.

Every output path is declared before anything runs (provenance.declare_outputs); a change to any
other file, or a new commit, during the pipeline fails the gate runs. Each finished trial is saved
at once under results/raw/checkpoints/ (a restart at the same commit resumes from there).

Launch detached (macOS has no `setsid` command; perl's POSIX::setsid does the same: the job gets
its own session, so closing the terminal or Claude session does not stop it):
    nohup perl -MPOSIX -e 'POSIX::setsid() or die "setsid: $!"; exec @ARGV' \
        caffeinate -i /opt/homebrew/Caskroom/miniforge/base/bin/conda run --no-capture-output -n propofly \
        python scripts/phase4_pipeline.py > logs/phase4_pipeline.log 2>&1 &

n_proc: since Gate 1 the default is config/compute.yaml (3); the memory rule below is still applied
as a ceiling, n_proc = min(config, 4 cores, floor(12 GiB / pilot peak)).
"""
import json
import math
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "scripts"))

from propofly import gate1_eval  # noqa: E402
from propofly.brian_cache import cache_stats  # noqa: E402
from propofly.provenance import declare_outputs, start_run, write_provenance  # noqa: E402
from propofly.run import run_experiment  # noqa: E402
from run_baseline import plan_from_config  # noqa: E402

SCRIPT = "scripts/phase4_pipeline.py"
PILOT_RATE, PILOT_N_RUN, PILOT_N_PROC = 100, 5, 1
MEMORY_BUDGET_MB = 12 * 1024      # 12 GiB for workers (16 GB Mac minus ~4 GB for macOS + apps)
MAX_N_PROC = 4                    # performance cores on the M4
OUT = REPO / "results" / "baseline"
STOP_FILE = REPO / "logs" / "phase4_STOPPED.md"


def log(msg):
    print(f"[{datetime.now():%H:%M:%S}] {msg}", flush=True)


def stop(reason, details=""):
    STOP_FILE.parent.mkdir(parents=True, exist_ok=True)
    STOP_FILE.write_text(f"# Phase 4 pipeline STOPPED {datetime.now():%Y-%m-%d %H:%M}\n\n{reason}\n\n```\n{details}\n```\n")
    log(f"STOPPED: {reason} (written to {STOP_FILE.relative_to(REPO)})")
    sys.exit(1)


def choose_n_proc(peak_mb, configured=None):
    by_memory = math.floor(MEMORY_BUDGET_MB / peak_mb)
    cap = MAX_N_PROC if configured is None else min(MAX_N_PROC, int(configured))
    return min(cap, by_memory), by_memory


def main():
    t0 = time.perf_counter()
    cfg = yaml.safe_load((REPO / "config" / "baseline.yaml").read_text())
    log(f"config/baseline.yaml: {cfg}")
    cache_before = cache_stats()
    log(f"Brian cache before: {cache_before}")

    pilot = plan_from_config(cfg, PILOT_RATE, PILOT_N_RUN)
    full = {r: plan_from_config(cfg, r) for r in cfg["r_poi_hz"]}
    g1 = gate1_eval.output_paths(OUT)
    pipe_report, pipe_prov = OUT / "phase4_pipeline_report.md", OUT / "phase4_pipeline.provenance.json"
    declared = declare_outputs([pilot["prov_path"], *(p["prov_path"] for p in full.values()),
                                *g1.values(), pipe_report, pipe_prov])
    log("declared outputs (the only files allowed to change):\n    " + "\n    ".join(declared))
    session = start_run(SCRIPT, gate=True, declared_outputs=declared)   # refuses on a dirty tree
    log(f"clean tree at commit {session['git_at_start']['repo_commit'][:7]}")

    # 1. pilot
    try:
        prec = run_experiment(pilot, n_proc=PILOT_N_PROC, gate=False, script=SCRIPT,
                              declared_outputs=declared, determinism_check=True, log=log)
    except Exception:
        stop("The pilot raised an error.", traceback.format_exc())
    if prec["tree_state"] != "clean":
        stop("The pilot ran on a dirty tree.", json.dumps(prec["git_at_write"], indent=1))
    if not prec["determinism_check"]["identical"]:
        stop("Determinism check failed: trial 0 rerun with the same seed gave different spikes.")
    peak = prec["max_worker_peak_rss_mb"]
    sims = [t["sim_wall_s"] for t in prec["per_trial"]]
    procs = [t["parent_wall_s"] for t in prec["per_trial"]]
    log(f"pilot done: MN9 {prec['summary']['mn9']['mean']:.2f} Hz, GRN {prec['summary']['sugar_grn_mean_hz']:.2f} Hz; "
        f"per-worker peak {peak:.0f} MB; per-trial sim {[round(s) for s in sims]} s, "
        f"process {[round(s) for s in procs]} s")

    # 2. n_proc
    configured = yaml.safe_load((REPO / "config" / "compute.yaml").read_text())["n_proc"]
    n_proc, by_memory = choose_n_proc(peak, configured)
    log(f"n_proc rule: floor({MEMORY_BUDGET_MB} MB / {peak:.0f} MB) = {by_memory}; "
        f"cap {MAX_N_PROC} performance cores; config/compute.yaml n_proc {configured} -> n_proc = {n_proc}")
    if n_proc < 1:
        stop(f"Memory budget cannot fit 1 worker: per-worker peak {peak:.0f} MB > {MEMORY_BUDGET_MB} MB.")
    per_trial_s = max(procs[1:] or procs)
    est = sum(p["n_run"] for p in full.values()) * per_trial_s / n_proc
    log(f"estimate for both full runs: ~{est / 60:.0f} min (from pilot {per_trial_s:.0f} s/trial, "
        f"{n_proc} at a time; parallel trials may each run slower)")

    # 3. full runs
    recs = {}
    for r, plan in full.items():
        try:
            recs[r] = run_experiment(plan, n_proc=n_proc, gate=True, script=SCRIPT,
                                     declared_outputs=declared, log=log)
        except Exception:
            stop(f"The full {r} Hz run raised an error.", traceback.format_exc())
        s = recs[r]["summary"]
        log(f"full {r} Hz done: MN9 {s['mn9']['mean']:.2f} ± {s['mn9']['sd']:.2f} Hz, "
            f"GRN {s['sugar_grn_mean_hz']:.2f} Hz, peak {recs[r]['max_worker_peak_rss_mb']:.0f} MB, "
            f"{recs[r]['total_wall_s'] / 60:.1f} min")

    # 4. Gate 1
    try:
        df, gate_pass = gate1_eval.run_gate1({r: p["prov_path"] for r, p in full.items()}, cfg, declared,
                                             script=SCRIPT, out_dir=OUT)
    except Exception:
        stop("Gate 1 evaluation raised an error.", traceback.format_exc())
    cache_after = cache_stats()
    log(f"Brian cache after: {cache_after}")

    lines = [f"# Phase 4 pipeline — Gate 1 {'PASS' if gate_pass else 'FAIL'}", "",
             f"Commit {session['git_at_start']['repo_commit'][:7]}, finished {datetime.now():%Y-%m-%d %H:%M}, "
             f"total {(time.perf_counter() - t0) / 60:.0f} min.", "",
             f"- Pilot ({PILOT_RATE} Hz, {PILOT_N_RUN} trials, 1 worker): per-worker peak **{peak:.0f} MB**; "
             f"trial 0 rerun identical: {prec['determinism_check']['identical']}.",
             f"- n_proc = min(config {configured}, {MAX_N_PROC}, floor({MEMORY_BUDGET_MB} / {peak:.0f})) = **{n_proc}**.",
             *[f"- Full {r} Hz: {recs[r]['exp_name']}, {recs[r]['total_wall_s'] / 60:.0f} min, "
               f"peak {recs[r]['max_worker_peak_rss_mb']:.0f} MB, tree {recs[r]['tree_state']}." for r in recs],
             f"- Brian cache: before {cache_before['n_files']} files / {cache_before['mb']} MB, "
             f"after {cache_after['n_files']} files / {cache_after['mb']} MB.", "",
             f"Details: `{g1['md'].relative_to(REPO)}`, `{g1['csv'].relative_to(REPO)}`, "
             f"`{g1['png'].relative_to(REPO)}`."]
    pipe_report.write_text("\n".join(lines) + "\n")
    write_provenance(session, pipe_prov, {
        "pilot": pilot["exp_name"], "full": {str(r): p["exp_name"] for r, p in full.items()},
        "pilot_max_worker_peak_rss_mb": peak, "memory_budget_mb": MEMORY_BUDGET_MB,
        "max_n_proc": MAX_N_PROC, "n_proc": n_proc, "gate_pass": gate_pass,
        "brian_cache": {"before": cache_before, "after": cache_after}})
    log(f"GATE 1: {'PASS' if gate_pass else 'FAIL'} — {g1['md'].relative_to(REPO)}. Pipeline finished; STOP.")


if __name__ == "__main__":
    main()
