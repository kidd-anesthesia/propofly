"""Gate 1 evaluation end-to-end on Shiu's own reference files used as 'ours' (must pass, z = 0)."""
import hashlib
import json

import yaml

from propofly import gate1_eval
from propofly.data import REPO, SHIU


def test_reference_against_itself_passes(tmp_path):
    cfg = yaml.safe_load((REPO / "config" / "baseline.yaml").read_text())
    provs = {}
    for r, name in gate1_eval.REFERENCE.items():
        raw = SHIU / "results" / "example" / name
        p = tmp_path / f"sugarR_{r}Hz__fake.provenance.json"
        p.write_text(json.dumps({
            "r_poi_hz": r, "n_run": cfg["n_run"], "t_run_ms": cfg["t_run_ms"], "gate": True,
            "tree_state": "clean",
            "raw_spikes": {"path": str(raw.relative_to(REPO)), "n_spikes": 0,
                           "sha256": hashlib.sha256(raw.read_bytes()).hexdigest()},
            "git_at_start": {"repo_commit": "a" * 40, "submodule_clean": True, "submodule_commit": "91bdd1e"},
            "git_at_write": {"submodule_clean": True}}))
        provs[r] = p
    df, ok, details = gate1_eval.evaluate(provs, cfg)
    assert ok
    for r in provs:
        assert details[r]["welch_mn9"]["diff"] == 0 and details[r]["welch_grn"]["diff"] == 0
    assert abs(details[100]["welch_mn9"]["ours_mean"] - 67.03) < 0.01
    gate1_eval.plot(details, cfg, tmp_path / "f.png")
    assert (tmp_path / "f.png").stat().st_size > 10_000
    assert "PASS" in gate1_eval.report_markdown(df, ok, details, cfg)
