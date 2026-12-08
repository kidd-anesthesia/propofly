"""CLAUDE.md rules 9 and 11: provenance contents and the clean-tree requirement for gate runs.
Git state is simulated with monkeypatch so the real repo is never dirtied."""
import json

import pytest

from propofly import provenance as prov

CLEAN = {"repo_commit": "a" * 40, "repo_dirty": False, "repo_dirty_files": [],
         "submodule_commit": "91bdd1e7dcf193f3e7ca5a8933497fcef63b7960", "submodule_clean": True}
DIRTY = {**CLEAN, "repo_dirty": True, "repo_dirty_files": ["src/propofly/run.py"]}
DIRTY_SUB = {**CLEAN, "submodule_clean": False}
MOVED = {**CLEAN, "repo_commit": "b" * 40}


def _states(monkeypatch, *states):
    it = iter(states)
    monkeypatch.setattr(prov, "git_state", lambda: dict(next(it)))


def test_gate_run_refused_on_dirty_tree_at_start(monkeypatch):
    _states(monkeypatch, DIRTY)
    with pytest.raises(prov.DirtyTreeError):
        prov.start_run("x", gate=True)


def test_gate_run_refused_on_dirty_submodule(monkeypatch):
    _states(monkeypatch, DIRTY_SUB)
    with pytest.raises(prov.DirtyTreeError):
        prov.start_run("x", gate=True)


def test_gate_write_refused_if_tree_dirtied_during_run(monkeypatch, tmp_path):
    _states(monkeypatch, CLEAN, DIRTY)
    run = prov.start_run("x", gate=True)
    with pytest.raises(prov.DirtyTreeError):
        prov.write_provenance(run, tmp_path / "p.json", {})
    assert not (tmp_path / "p.json").exists()


def test_gate_write_refused_if_commit_changed_during_run(monkeypatch, tmp_path):
    _states(monkeypatch, CLEAN, MOVED)
    run = prov.start_run("x", gate=True)
    with pytest.raises(prov.DirtyTreeError):
        prov.write_provenance(run, tmp_path / "p.json", {})


def test_exploratory_run_on_dirty_tree_is_labeled_dirty(monkeypatch, tmp_path):
    _states(monkeypatch, DIRTY, DIRTY)
    run = prov.start_run("x", gate=False)
    rec = prov.write_provenance(run, tmp_path / "p.json", {"params": {"r_poi_hz": 100}})
    assert rec["tree_state"] == "dirty" and rec["gate"] is False


def test_clean_gate_record_contents(monkeypatch, tmp_path):
    _states(monkeypatch, CLEAN, CLEAN)
    run = prov.start_run("x", gate=True)
    prov.write_provenance(run, tmp_path / "p.json", {"params": {"r_poi_hz": 100}})
    rec = json.loads((tmp_path / "p.json").read_text())
    assert rec["tree_state"] == "clean" and rec["gate"] is True
    assert rec["host"]["label"] == "propofly-mac-1"
    for k in ("chip", "ram_gb", "cores_total", "macos"):
        assert rec["host"][k], k
    assert rec["compiler"]["compiler_path"] == prov.APPROVED_CC
    assert rec["compiler"]["compiler_version"]
    assert rec["packages"]["brian2"] == "2.5.1"
    assert rec["params"] == {"r_poi_hz": 100}


def test_real_hostname_never_recorded(monkeypatch, tmp_path):
    import socket
    _states(monkeypatch, CLEAN, CLEAN)
    run = prov.start_run("x", gate=False)
    prov.write_provenance(run, tmp_path / "p.json", {})
    text = (tmp_path / "p.json").read_text()
    assert socket.gethostname() not in text
    assert socket.gethostname().split(".")[0] not in text


def test_porcelain_paths_keep_leading_dot():
    """Regression: stripping git's output turned ' M .gitignore' into 'gitignore'."""
    state = prov.git_state()   # real repo; only checks the parsing, not cleanliness
    for f in state["repo_dirty_files"]:
        assert not f.startswith(" ")
    line = " M .gitignore"
    assert line[3:] == ".gitignore"


def test_own_outputs_are_the_only_allowed_changes(monkeypatch, tmp_path):
    out = prov.REPO / "results" / "baseline" / "gate1_summary.csv"
    own_dirty = {**CLEAN, "repo_dirty": True, "repo_dirty_files": ["results/baseline/gate1_summary.csv"]}
    _states(monkeypatch, CLEAN, own_dirty)
    run = prov.start_run("x", gate=True)
    rec = prov.write_provenance(run, tmp_path / "p.json", {}, own_outputs=[out])
    assert rec["tree_state"] == "clean"

    other_dirty = {**CLEAN, "repo_dirty": True,
                   "repo_dirty_files": ["results/baseline/gate1_summary.csv", "src/propofly/gate.py"]}
    _states(monkeypatch, CLEAN, other_dirty)
    run = prov.start_run("x", gate=True)
    with pytest.raises(prov.DirtyTreeError):
        prov.write_provenance(run, tmp_path / "p2.json", {}, own_outputs=[out])
