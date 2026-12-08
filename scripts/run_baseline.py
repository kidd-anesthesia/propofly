"""Run ONE v630 sugar -> MN9 baseline experiment (Prompt 01, Phase 4). The normal route is
scripts/phase4_pipeline.py (pilot -> n_proc -> both full runs -> Gate 1); this is for single runs.

  Pilot (exploratory, never used for the gate):
      conda run -n propofly python scripts/run_baseline.py --rate 100 --n-proc 1 --pilot-n-run 5
  Full (gate run; needs a clean, committed tree; n_run etc. from config/baseline.yaml):
      conda run -n propofly python scripts/run_baseline.py --rate 100
  --n-proc defaults to config/compute.yaml (3).
"""
import argparse
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from propofly.provenance import declare_outputs  # noqa: E402
from propofly.run import plan_experiment, run_experiment  # noqa: E402


def plan_from_config(cfg, rate, pilot_n_run=None):
    pilot = pilot_n_run is not None
    if rate not in cfg["r_poi_hz"]:
        raise ValueError(f"rate {rate} is not in config/baseline.yaml r_poi_hz {cfg['r_poi_hz']}")
    return plan_experiment(
        label=f"{'pilot_' if pilot else ''}sugarR_{rate}Hz", r_poi_hz=rate,
        n_run=pilot_n_run if pilot else cfg["n_run"], t_run_ms=cfg["t_run_ms"],
        seed_base=cfg["seed_base"], connectome=cfg["connectome"], perturbation=None,
        prov_dir=REPO / "results" / ("pilot" if pilot else "baseline"))


def print_record(rec):
    s = rec["summary"]
    print(f"\n{rec['exp_name']}: tree_state={rec['tree_state']} gate={rec['gate']}")
    print(f"  wall {rec['total_wall_s']:.1f} s total; per-trial sim "
          f"{[round(t['sim_wall_s'], 1) for t in rec['per_trial']]}")
    print(f"  max worker peak RSS {rec['max_worker_peak_rss_mb']:.0f} MB")
    print(f"  MN9 {s['mn9']['mean']:.2f} ± {s['mn9']['sd']:.2f} Hz (ddof=0)")
    print(f"  sugar GRN mean {s['sugar_grn_mean_hz']:.2f} Hz")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--rate", type=int, required=True)
    ap.add_argument("--n-proc", type=int, default=None, help="default: config/compute.yaml")
    ap.add_argument("--pilot-n-run", type=int, default=None)
    args = ap.parse_args()
    cfg = yaml.safe_load((REPO / "config" / "baseline.yaml").read_text())
    n_proc = args.n_proc or yaml.safe_load((REPO / "config" / "compute.yaml").read_text())["n_proc"]
    pilot = args.pilot_n_run is not None
    plan = plan_from_config(cfg, args.rate, args.pilot_n_run)
    rec = run_experiment(plan, n_proc=n_proc, gate=not pilot, script="scripts/run_baseline.py",
                         declared_outputs=declare_outputs([plan["prov_path"]]), determinism_check=pilot)
    print_record(rec)
