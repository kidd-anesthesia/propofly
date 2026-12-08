"""Diff config/neurons.yaml against Shiu's example.ipynb (pinned submodule) programmatically.

Parses the notebook cells as Python (ast, no execution) to extract `neu_sugar` and `id_mn9`,
then checks the YAML values are strings, convert exactly to int64, and match in order and count.
Run:  conda run -n propofly python scripts/check_neuron_ids.py
"""
import ast
import json
import sys
from pathlib import Path

import numpy as np
import yaml

REPO = Path(__file__).resolve().parents[1]
NB = REPO / "external" / "Drosophila_brain_model" / "example.ipynb"
CFG = REPO / "config" / "neurons.yaml"

found = {}
for cell in json.loads(NB.read_text())["cells"]:
    if cell["cell_type"] != "code":
        continue
    try:
        tree = ast.parse("".join(cell["source"]))
    except SyntaxError:  # cells with notebook magics
        continue
    for node in ast.walk(tree):
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in ("neu_sugar", "id_mn9"):
                found[name] = ast.literal_eval(node.value)

cfg = yaml.safe_load(CFG.read_text())["v630"]
problems = []
for s in cfg["sugar_grn_right"] + [cfg["mn9"]]:
    if not isinstance(s, str):
        problems.append(f"not a string in YAML: {s!r} ({type(s).__name__})")
sugar = np.array([int(s) for s in cfg["sugar_grn_right"]], dtype=np.int64)
mn9 = np.int64(int(cfg["mn9"]))
assert sugar.dtype == np.int64

nb_sugar = np.array(found["neu_sugar"], dtype=np.int64)
if len(sugar) != 21:
    problems.append(f"YAML has {len(sugar)} sugar IDs, expected 21")
if len(set(sugar.tolist())) != len(sugar):
    problems.append("duplicate sugar IDs in YAML")
if not np.array_equal(sugar, nb_sugar):
    problems.append(f"sugar IDs differ: only-in-YAML={sorted(set(sugar.tolist()) - set(nb_sugar.tolist()))} "
                    f"only-in-notebook={sorted(set(nb_sugar.tolist()) - set(sugar.tolist()))}")
if mn9 != np.int64(found["id_mn9"]):
    problems.append(f"MN9 differs: YAML {mn9} vs notebook {found['id_mn9']}")

print(f"notebook: {len(nb_sugar)} sugar IDs, MN9 {found['id_mn9']}")
print(f"YAML:     {len(sugar)} sugar IDs, MN9 {mn9}  (stored as strings, loaded as {sugar.dtype})")
if problems:
    print("FAIL:\n  " + "\n  ".join(problems))
    sys.exit(1)
print("PASS: config/neurons.yaml matches example.ipynb exactly (same 21 IDs, same order, same MN9)")
