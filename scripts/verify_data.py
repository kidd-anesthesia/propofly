"""Verify the v630 connectome against the known facts (Prompt 01, Phase 2). No simulation.

Prints every check with the actual number. Exit code 1 if any required check fails.
Run:  conda run -n propofly python scripts/verify_data.py
"""
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from propofly import expected  # noqa: E402
from propofly.data import load_connectome  # noqa: E402
from propofly.ids import load_neuron_ids  # noqa: E402
from propofly.integrity import compute_stats  # noqa: E402
from propofly.provenance import start_run, write_provenance  # noqa: E402

VERSION = "v630"
RUN = start_run("scripts/verify_data.py", gate=False)

conn = load_connectome(VERSION)
stats = compute_stats(conn)
cfg = load_neuron_ids(REPO / "config" / "neurons.yaml", VERSION)

checks = []  # (name, expected, actual)
for key, exp in expected.V630.items():
    checks.append((key, exp, stats[key]))
checks += [
    ("edge indices within 0..N-1", True, stats["indices_in_range"]),
    ("Presynaptic_ID == ids[Presynaptic_Index] (edges)", conn.n_edges, stats["pre_id_matches"]),
    ("Postsynaptic_ID == ids[Postsynaptic_Index] (edges)", conn.n_edges, stats["post_id_matches"]),
    ("presynaptic neurons with mixed-sign outputs", 0, stats["n_mixed_sign_presynaptic"]),
    ("sugar GRNs present (of 21)", 21, sum(int(i) in conn.idmap for i in cfg["sugar_grn_right"])),
    ("MN9 present", True, int(cfg["mn9"]) in conn.idmap),
    ("MN9 in YAML == known MN9", expected.MN9, int(cfg["mn9"])),
]
# the lookup must also succeed through the one mapping function (raises if anything is missing)
sugar_idx = conn.idmap.to_index(cfg["sugar_grn_right"])
mn9_idx = conn.idmap.to_index(cfg["mn9"])

failed = 0
print(f"Connectome {VERSION}: required checks")
for name, exp, act in checks:
    ok = exp == act
    failed += not ok
    fmt = (lambda x: f"{x:,}" if isinstance(x, int) and not isinstance(x, bool) else str(x))
    print(f"  {'PASS' if ok else 'FAIL'}  {name}: expected {fmt(exp)}, got {fmt(act)}")

print("\nInformational (no expected value given in the prompt):")
for key in ("n_presynaptic_neurons", "n_inhibitory_presynaptic", "excitatory_values",
            "weight_equals_sign_times_count", "min_connectivity", "n_self_loops",
            "n_duplicate_pre_post_pairs", "n_incomplete_neurons", "mixed_sign_examples"):
    print(f"  {key}: {stats[key]}")
print(f"  sugar GRN Brian indices: {sugar_idx.tolist()}")
print(f"  MN9 Brian index: {mn9_idx.tolist()}")

out = REPO / "results" / "integrity" / f"verify_data_{VERSION}.json"
write_provenance(RUN, out, {"connectome": VERSION, "stats": stats,
                            "checks": [{"name": n, "expected": e, "actual": a, "pass": e == a}
                                       for n, e, a in checks]})
print(f"\n{len(checks) - failed}/{len(checks)} required checks passed. Written: {out.relative_to(REPO)}")
sys.exit(1 if failed else 0)
