"""Provenance for every run (CLAUDE.md rules 9 and 11).

Usage:
    run = start_run("scripts/run_baseline.py", gate=True)   # refuses immediately if gate and dirty
    ... do the work ...
    write_provenance(run, out_path, {"params": ..., "seeds": ...})

Every record contains: git state at start AND at write time (repo + submodule), the compiler
(path + version), package versions, a fixed host label plus hardware, wall time and peak memory.

Rule 11: a result used for a gate must come from a clean, committed working tree. With gate=True,
start_run and write_provenance raise if the repo or submodule has any uncommitted change
(including untracked files), or if HEAD moved during the run. Exploratory runs (gate=False) may
proceed on a dirty tree but are labeled tree_state="dirty" and gate=False.

Compiler (approved 2026-12-07, docs/decisions.md): Apple clang (/usr/bin/clang), set as CC/CXX
inside the `propofly` conda env.
"""
import json
import os
import platform
import resource
import shutil
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
SHIU = REPO / "external" / "Drosophila_brain_model"

HOST_LABEL = "propofly-mac-1"   # fixed label; the real hostname is never recorded
APPROVED_CC = "/usr/bin/clang"
APPROVED_CXX = "/usr/bin/clang++"
PACKAGES = ("brian2", "numpy", "Cython", "pandas", "pyarrow", "scipy", "yaml", "matplotlib",
            "joblib", "setuptools")


class DirtyTreeError(RuntimeError):
    """Raised when a gate result would come from an uncommitted working tree."""


# ---------------------------------------------------------------- compiler
def _version(exe):
    out = subprocess.run([exe, "--version"], capture_output=True, text=True, check=True).stdout
    return out.splitlines()[0].strip()


def compiler_info(require_approved=True):
    """The C/C++ compiler Brian's Cython builds will use (path + version).

    Brian compiles through setuptools/distutils, which takes the compiler from CC/CXX. With
    require_approved=True, raise unless they are the approved Apple clang.
    """
    from setuptools._distutils import ccompiler, sysconfig as du_sysconfig

    cc = ccompiler.new_compiler()
    du_sysconfig.customize_compiler(cc)
    used = cc.compiler_so[0]
    used_path = shutil.which(used) or used
    info = {
        "env_CC": os.environ.get("CC"),
        "env_CXX": os.environ.get("CXX"),
        "compiler_path": used_path,
        "compiler_version": _version(used_path),
        "cxx_version": _version(os.environ["CXX"]) if os.environ.get("CXX") else None,
    }
    if require_approved and (info["env_CC"] != APPROVED_CC or info["env_CXX"] != APPROVED_CXX
                             or used_path != APPROVED_CC):
        raise RuntimeError(
            f"Compiler is not the approved Apple clang: {info}. "
            "Run inside the propofly env (conda run -n propofly ...), which sets CC/CXX.")
    return info


# ---------------------------------------------------------------- host
def _sysctl(key):
    try:
        return subprocess.run(["sysctl", "-n", key], capture_output=True, text=True,
                              check=True).stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return None


def host_info():
    """Fixed host label plus hardware. No hostname, username or serial number."""
    mem = _sysctl("hw.memsize")
    perf, eff = _sysctl("hw.perflevel0.physicalcpu"), _sysctl("hw.perflevel1.physicalcpu")
    return {
        "label": HOST_LABEL,
        "chip": _sysctl("machdep.cpu.brand_string") or platform.processor(),
        "ram_gb": round(int(mem) / 2**30, 1) if mem else None,
        "cores_total": os.cpu_count(),
        "cores_performance": int(perf) if perf else None,
        "cores_efficiency": int(eff) if eff else None,
        "macos": platform.mac_ver()[0],
        "arch": platform.machine(),
    }


# ---------------------------------------------------------------- git
def _git(*args, strip=True):
    out = subprocess.run(["git", *args], capture_output=True, text=True, check=True).stdout
    # porcelain status lines start with a meaningful space (" M path"): never strip those
    return out.strip() if strip else out.rstrip("\n")


def git_state():
    repo_status = _git("-C", str(REPO), "status", "--porcelain", "--untracked-files=all", strip=False)
    sub_status = _git("-C", str(SHIU), "status", "--porcelain", "--untracked-files=all", strip=False)
    dirty_files = [line[3:] for line in repo_status.splitlines()]
    return {
        "repo_commit": _git("-C", str(REPO), "rev-parse", "HEAD"),
        "repo_dirty": bool(repo_status),
        "repo_dirty_files": dirty_files,
        "submodule_commit": _git("-C", str(SHIU), "rev-parse", "HEAD"),
        "submodule_clean": sub_status == "",
    }


def _is_clean(state, own_outputs=()):
    """Clean = no uncommitted change except files this run itself wrote (own_outputs)."""
    own = {str(Path(p).resolve().relative_to(REPO)) for p in own_outputs}
    others = [f for f in state["repo_dirty_files"] if f not in own]
    return not others and state["submodule_clean"]


# ---------------------------------------------------------------- versions
def package_versions():
    import importlib

    out = {"python": platform.python_version()}
    for name in PACKAGES:
        try:
            out[name] = importlib.import_module(name).__version__
        except Exception as e:  # noqa: BLE001
            out[name] = f"unavailable ({type(e).__name__})"
    return out


# ---------------------------------------------------------------- run lifecycle
def start_run(script, gate):
    """Record the starting state. For gate runs, refuse immediately on a dirty tree."""
    state = git_state()
    if gate and not _is_clean(state):
        raise DirtyTreeError(
            "Gate runs require a clean, committed working tree (CLAUDE.md rule 11). "
            f"Uncommitted: {state['repo_dirty_files'] or '(submodule changes)'}")
    return {"script": script, "gate": bool(gate), "git_at_start": state,
            "started_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "_t0": time.perf_counter()}


def write_provenance(run, out_path, payload, own_outputs=()):
    """Write the provenance JSON. Re-checks git state; gate results are refused unless the tree
    was clean at start and at write time, at the same commit.

    own_outputs: files this run wrote itself (e.g. a summary CSV or figure). They are the only
    uncommitted changes allowed at write time; anything else makes the tree dirty.
    """
    end = git_state()
    start = run["git_at_start"]
    clean = (_is_clean(start) and _is_clean(end, own_outputs)
             and start["repo_commit"] == end["repo_commit"])
    if run["gate"] and not clean:
        raise DirtyTreeError(
            "Refusing to write a gate result: the working tree was not clean and committed for "
            f"the whole run (start {start['repo_commit'][:7]} dirty={start['repo_dirty']}, "
            f"end {end['repo_commit'][:7]} dirty={end['repo_dirty']}). CLAUDE.md rule 11.")
    record = {
        "script": run["script"],
        "gate": run["gate"],
        "tree_state": "clean" if clean else "dirty",
        "own_outputs": [str(Path(p).resolve().relative_to(REPO)) for p in own_outputs],
        "git_at_start": start,
        "git_at_write": end,
        "started_at": run["started_at"],
        "written_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "wall_time_s": round(time.perf_counter() - run["_t0"], 3),
        "peak_rss_mb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 2**20, 1),  # macOS: bytes
        "host": host_info(),
        "compiler": compiler_info(require_approved=True),
        "packages": package_versions(),
        **payload,
    }
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(record, indent=2, default=str) + "\n")
    return record
