"""Gate 1 evaluation, standalone (the Phase 4 pipeline calls the same code).

Reads the one full run per rate in results/baseline/, compares with Shiu's shipped outputs, and
writes gate1_summary.csv, gate1_mn9_per_trial.png, gate1_report.md and gate1.provenance.json.
Gate run: needs a clean, committed tree; only those four files are declared as outputs.

    conda run -n propofly python scripts/gate1.py
"""
import sys
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from propofly import gate1_eval  # noqa: E402
from propofly.provenance import declare_outputs  # noqa: E402

OUT = REPO / "results" / "baseline"


if __name__ == "__main__":
    import pandas as pd
    cfg = yaml.safe_load((REPO / "config" / "baseline.yaml").read_text())
    prov_paths = {}
    for r in cfg["r_poi_hz"]:
        found = sorted(OUT.glob(f"sugarR_{r}Hz__*.provenance.json"))
        if len(found) != 1:
            sys.exit(f"expected exactly one full run for {r} Hz in {OUT}, found {[p.name for p in found]}")
        prov_paths[r] = found[0]
    df, ok = gate1_eval.run_gate1(prov_paths, cfg, declare_outputs(gate1_eval.output_paths(OUT).values()),
                                  script="scripts/gate1.py", out_dir=OUT)
    pd.set_option("display.width", 200, "display.max_colwidth", 70)
    print(df.to_string(index=False))
    print(f"\nGATE 1: {'PASS' if ok else 'FAIL'}")
