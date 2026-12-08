"""Provenance helpers shared by every script that writes a provenance JSON (CLAUDE.md rule 9).

Approved 2026-12-07 (docs/decisions.md): Cython extensions are compiled with Apple clang
(/usr/bin/clang), set as CC/CXX inside the `propofly` conda env. Every provenance JSON records the
compiler path and version via `compiler_info()`.
"""
import os
import shutil
import subprocess

APPROVED_CC = "/usr/bin/clang"
APPROVED_CXX = "/usr/bin/clang++"


def _version(exe):
    out = subprocess.run([exe, "--version"], capture_output=True, text=True, check=True).stdout
    return out.splitlines()[0].strip()


def compiler_info(require_approved=True):
    """Return the C/C++ compiler that Brian's Cython builds will use (path + version).

    Brian compiles through setuptools/distutils, which takes the compiler from the CC/CXX
    environment variables. With require_approved=True, raise if they are not the approved
    Apple clang, so a run can never silently use a different compiler.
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
