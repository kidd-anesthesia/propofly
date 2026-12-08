"""Phase 1 environment check (Prompt 01, step 4).

1. Imports Shiu's model.py from the pinned submodule and records which file was imported.
2. Runs a 10-neuron toy network with Shiu's own neuron equations, threshold and reset, using
   prefs.codegen.target = 'cython', and confirms every code object is Cython (no numpy fallback).
3. Probes what the reset statement's `w = 0` does in Brian 2 (Shiu's code is NOT edited; we only
   read his default_params and build small toy groups from them).

Run:  conda run -n propofly python scripts/check_env.py
"""
import copy
import json
import os
import platform
import sys
import sysconfig
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SHIU = REPO / "external" / "Drosophila_brain_model"
sys.path.insert(0, str(SHIU))
sys.path.insert(0, str(REPO / "src"))

import numpy as np  # noqa: E402
import brian2  # noqa: E402
from brian2 import (NeuronGroup, PoissonInput, SpikeMonitor, Network, prefs,  # noqa: E402
                    mV, ms, Hz, defaultclock)
import model as shiu_model  # noqa: E402

N_TOY = 10
T_TOY = 200 * ms
SEED = 20261201
results = {}


def section(title):
    print(f"\n=== {title}")


# ---------------------------------------------------------------- provenance of the import
section("Imported reference model")
model_path = str(Path(shiu_model.__file__).resolve())
print("model.py imported from:", model_path)
assert model_path == str((SHIU / "model.py").resolve()), "model.py was NOT imported from the submodule"
results["model_py_path"] = model_path

# ---------------------------------------------------------------- compiler
section("Compiler")
from propofly.provenance import compiler_info  # noqa: E402
compiler = compiler_info(require_approved=True)
for k, v in compiler.items():
    print(f"{k}: {v}")
print("sysconfig CC (Python build default, NOT used):", sysconfig.get_config_var("CC"))
results["compiler"] = compiler


def toy_group(params, reset, namespace):
    g = NeuronGroup(N_TOY, model=params["eqs"], method="linear", threshold=params["eq_th"],
                    reset=reset, refractory="rfc", namespace=namespace)
    g.v = params["v_0"]
    g.g = 0 * mV
    g.rfc = params["t_rfc"]
    return g


def run_toy(reset, namespace, extra_ns_name=None):
    """Toy: Shiu's equations; neurons 0-4 driven by PoissonInput exactly as Shiu's poi() does."""
    params = copy.deepcopy(shiu_model.default_params)
    brian2.seed(SEED)
    neu = toy_group(params, reset, namespace)
    inputs = []
    for i in range(5):
        inputs.append(PoissonInput(target=neu[i:i + 1], target_var="v", N=1, rate=100 * Hz,
                                   weight=params["w_syn"] * params["f_poi"]))
        neu[i].rfc = 0 * ms
    mon = SpikeMonitor(neu)
    net = Network(neu, mon, *inputs)
    net.run(T_TOY)
    return neu, net, mon


# ---------------------------------------------------------------- cython toy
section("Cython code generation, 10-neuron toy (Shiu's equations)")
prefs.codegen.target = "cython"
params0 = copy.deepcopy(shiu_model.default_params)
neu, net, mon = run_toy(params0["eq_rst"], params0)
# Brian stores code objects behind weakref proxies; __class__ is forwarded to the real object.
classes = sorted({c.__class__.__name__ for obj in net.objects for c in getattr(obj, "_code_objects", [])
                  if c is not None})
print("prefs.codegen.target:", prefs.codegen.target)
print("code object classes used:", classes)
print("spikes:", mon.num_spikes, "per neuron:", list(mon.count[:]))
assert classes and all(c == "CythonCodeObject" for c in classes), f"fallback detected: {classes}"
assert mon.num_spikes > 0
results["codeobject_classes"] = classes
results["toy_spikes"] = int(mon.num_spikes)

# ---------------------------------------------------------------- what does `w = 0` do?
section("Reset statement probe: " + repr(params0["eq_rst"]))
print("'w' in NeuronGroup variables:", "w" in neu.variables)
print("'w' in Shiu's default_params (the namespace):", "w" in params0)
reset_code = neu.resetter["spike"].codeobj.code
print("--- generated reset code (lines mentioning w) ---")
for line in str(reset_code).splitlines():
    if line.strip().startswith(("w ", "w=", "_lio")) or " w " in line or line.strip().startswith("cdef") and " w" in line:
        print("   ", line.strip())
abstract = neu.resetter["spike"].abstract_code
print("abstract code:", repr(abstract))

# A: identical spikes with and without `w = 0`?
counts_with = np.array(mon.count[:])
times_with = np.array(mon.t / ms)
_, _, mon_no_w = run_toy("v = v_rst; g = 0 * mV", params0)
same = (np.array_equal(counts_with, np.array(mon_no_w.count[:]))
        and np.array_equal(times_with, np.array(mon_no_w.t / ms)))
print("A. spike trains identical with vs without `w = 0`:", same)
results["w_reset_identical_spikes"] = bool(same)

# B: does `w` resolve to an outside variable if one exists in the namespace?
ns_b = copy.deepcopy(params0)
ns_b["w"] = 7 * mV
try:
    run_toy(params0["eq_rst"], ns_b)
    outcome_b = "ran without error (w treated as local scratch variable, namespace value ignored)"
except Exception as e:  # noqa: BLE001
    outcome_b = f"ERROR {type(e).__name__}: {str(e).splitlines()[0][:200]}"
print("B. with 'w' = 7 mV added to the namespace:", outcome_b)
results["w_with_namespace_entry"] = outcome_b

# C: namespace=None (Brian looks in caller's scope) with a module-level `w` defined
# Brian then resolves external names from module globals, so every constant the equations need
# (and a `w`) is defined at module level here.
for _k in ("v_0", "v_rst", "v_th", "t_mbr", "tau"):
    globals()[_k] = params0[_k]
w = 3 * mV  # noqa: F841  -- deliberately defined in the calling scope
try:
    _, _, mon_c = run_toy(params0["eq_rst"], None)
    same_c = np.array_equal(counts_with, np.array(mon_c.count[:]))
    outcome_c = f"ran without error; spikes identical to Shiu's reset: {same_c}"
except Exception as e:  # noqa: BLE001
    cause = e.__cause__ or e
    outcome_c = f"ERROR {type(cause).__name__}: {str(cause).splitlines()[0][:300]}"
print("C. namespace=None with a `w` in the caller's scope:", outcome_c)
results["w_with_caller_scope"] = outcome_c

# ---------------------------------------------------------------- versions
section("Versions")
import pandas, pyarrow, scipy, yaml, matplotlib, joblib, pytest, Cython  # noqa: E401,E402
versions = {"python": platform.python_version(), "brian2": brian2.__version__, "numpy": np.__version__,
            "cython": Cython.__version__, "pandas": pandas.__version__, "pyarrow": pyarrow.__version__,
            "scipy": scipy.__version__, "pyyaml": yaml.__version__, "matplotlib": matplotlib.__version__,
            "joblib": joblib.__version__, "pytest": pytest.__version__,
            "machine": platform.machine(), "macos": platform.mac_ver()[0]}
for k, v in versions.items():
    print(f"{k:11s} {v}")
results["versions"] = versions

# ---------------------------------------------------------------- provenance (CLAUDE.md rule 9)
import hashlib, subprocess, socket, time, resource  # noqa: E401,E402


def _git(*args):
    return subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout.strip()


results["provenance"] = {
    "script": "scripts/check_env.py",
    "repo_commit": _git("-C", str(REPO), "rev-parse", "HEAD"),
    "repo_dirty": bool(_git("-C", str(REPO), "status", "--porcelain")),
    "submodule_commit": _git("-C", str(SHIU), "rev-parse", "HEAD"),
    "submodule_clean": _git("-C", str(SHIU), "status", "--porcelain") == "",
    "model_py_path": model_path,
    "compiler_path": compiler["compiler_path"],
    "compiler_version": compiler["compiler_version"],
    "model_py_sha256": hashlib.sha256(Path(model_path).read_bytes()).hexdigest(),
    "brian2_codegen_target": prefs.codegen.target,
    "toy_params": {"n_neurons": N_TOY, "t_run_ms": float(T_TOY / ms), "poisson_rate_hz": 100,
                   "seed": SEED, "reset": params0["eq_rst"]},
    "host": socket.gethostname(),
    "peak_rss_mb": resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20,  # macOS: bytes
    "written_at": time.strftime("%Y-%m-%dT%H:%M:%S%z"),
}
out = REPO / "results" / "env" / "check_env.provenance.json"
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(results, indent=2) + "\n")
print("\nprovenance written:", out.relative_to(REPO))
