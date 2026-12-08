"""Check our readout against Shiu's shipped outputs (Prompt 01, Phase 3). No simulation.

For sugarR_100Hz.parquet (100 Hz) and sugarR.parquet (~200 Hz):
  - MN9 per-trial rate (zero-filled): mean ± population SD (ddof=0) over 30 trials
  - mean sugar GRN rate (21 neurons, each zero-filled), which shows the commanded input rate
Cross-check: the same numbers from Shiu's own utils.get_rate (imported read-only from the submodule).
Run:  conda run -n propofly python scripts/check_golden.py
"""
import sys
from pathlib import Path

import numpy as np
import pandas as pd

REPO = Path(__file__).resolve().parents[1]
SHIU = REPO / "external" / "Drosophila_brain_model"
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(SHIU))

from propofly import expected  # noqa: E402
from propofly.ids import load_neuron_ids  # noqa: E402
from propofly.provenance import start_run, write_provenance  # noqa: E402
from propofly.readout import per_trial_rate, per_trial_rates, summary  # noqa: E402
import utils as shiu_utils  # noqa: E402

RUN = start_run("scripts/check_golden.py", gate=False)
N_RUN, T_RUN_S = expected.GOLDEN_N_RUN, expected.GOLDEN_T_RUN_S
cfg = load_neuron_ids(REPO / "config" / "neurons.yaml", "v630")
mn9, sugar = cfg["mn9"], cfg["sugar_grn_right"]

failed = 0
report = {}


def check(name, ok, detail):
    global failed
    failed += not ok
    print(f"  {'PASS' if ok else 'FAIL'}  {name}: {detail}")
    return bool(ok)


for fname, exp in expected.GOLDEN.items():
    path = SHIU / "results" / "example" / fname
    df = pd.read_parquet(path)
    assert df["flywire_id"].dtype == np.int64
    print(f"\n{fname}  (commanded ~{exp['commanded_hz']} Hz; {len(df):,} spikes, "
          f"{df['flywire_id'].nunique()} neurons fired, trials {df['trial'].min()}..{df['trial'].max()})")

    mn9_r = per_trial_rate(df, mn9, N_RUN, T_RUN_S)
    s = summary(mn9_r)
    sugar_r = per_trial_rates(df, sugar, N_RUN, T_RUN_S)        # (21, 30)
    sugar_per_neuron = sugar_r.mean(axis=1)
    sugar_mean = float(sugar_per_neuron.mean())

    # Shiu's own function on the same data (his table omits never-firing neurons)
    shiu_rate, shiu_std = shiu_utils.get_rate(df, t_run=T_RUN_S, n_run=N_RUN)
    col = df["exp_name"].iloc[0]
    shiu_mn9_mean = float(shiu_rate.loc[mn9, col])
    shiu_mn9_sd = float(shiu_std.loc[mn9, col])
    sugar_in_shiu = [int(i) for i in sugar if i in shiu_rate.index]
    shiu_sugar_mean = float(shiu_rate.loc[sugar_in_shiu, col].sum() / len(sugar))  # absent = 0

    check("MN9 mean (to 0.1 Hz)", round(s["mean"], 1) == exp["mn9_mean"],
          f"expected {exp['mn9_mean']}, got {s['mean']:.4f}")
    check("MN9 SD, ddof=0 (to 0.1 Hz)", round(s["sd"], 1) == exp["mn9_sd"],
          f"expected {exp['mn9_sd']}, got {s['sd']:.4f}")
    check("MN9 trials counted", s["n"] == N_RUN and not np.isnan(mn9_r).any(),
          f"n={s['n']}, zero-rate trials={int((mn9_r == 0).sum())}")
    check("sugar GRN mean rate (≈, to 1 Hz)", round(sugar_mean) == exp["sugar_mean_approx"],
          f"expected ≈{exp['sugar_mean_approx']}, got {sugar_mean:.4f} "
          f"(per-neuron range {sugar_per_neuron.min():.2f}..{sugar_per_neuron.max():.2f})")
    check("sugar GRNs all fired", (sugar_per_neuron > 0).all(),
          f"{int((sugar_per_neuron > 0).sum())}/21 with rate > 0")
    check("agrees with Shiu's get_rate (MN9 mean, SD; sugar mean)",
          np.isclose(s["mean"], shiu_mn9_mean) and np.isclose(s["sd"], shiu_mn9_sd)
          and np.isclose(sugar_mean, shiu_sugar_mean),
          f"Shiu: MN9 {shiu_mn9_mean:.4f} ± {shiu_mn9_sd:.4f}, sugar {shiu_sugar_mean:.4f}")
    if exp["commanded_hz"] == 200:
        check(f"200 Hz file was NOT made at the code default {expected.SHIU_DEFAULT_R_POI_HZ} Hz",
              abs(sugar_mean - exp["commanded_hz"]) < abs(sugar_mean - expected.SHIU_DEFAULT_R_POI_HZ),
              f"sugar mean {sugar_mean:.2f} Hz is {abs(sugar_mean - 200):.2f} from 200 and "
              f"{abs(sugar_mean - 150):.2f} from 150")

    report[fname] = {
        "commanded_hz": exp["commanded_hz"],
        "mn9": {**s, "per_trial_hz": mn9_r.tolist()},
        "sugar_grn_mean_hz": sugar_mean,
        "sugar_grn_per_neuron_hz": dict(zip([str(i) for i in sugar], sugar_per_neuron.tolist())),
        "shiu_get_rate": {"mn9_mean": shiu_mn9_mean, "mn9_sd": shiu_mn9_sd, "sugar_mean": shiu_sugar_mean},
        "n_spikes": int(len(df)),
        "n_neurons_fired": int(df["flywire_id"].nunique()),
    }

out = REPO / "results" / "golden" / "check_golden.json"
write_provenance(RUN, out, {"connectome": "v630", "n_run": N_RUN, "t_run_s": T_RUN_S,
                            "sd_ddof": 0, "failed_checks": failed, "files": report})
print(f"\n{'ALL PASS' if not failed else f'{failed} FAILED'}. Written: {out.relative_to(REPO)}")
sys.exit(1 if failed else 0)
