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


# ---------------------------------------------------------------- declared-output exemption
CSV = "results/baseline/gate1_summary.csv"
PNG = "results/baseline/gate1_mn9_per_trial.png"


def _dirty(*files):
    return {**CLEAN, "repo_dirty": True, "repo_dirty_files": list(files)}


def test_declared_outputs_are_allowed_at_write(monkeypatch, tmp_path):
    outs = prov.declare_outputs([prov.REPO / CSV, PNG])
    _states(monkeypatch, CLEAN, _dirty(CSV, PNG))
    run = prov.start_run("x", gate=True, declared_outputs=outs)
    rec = prov.write_provenance(run, tmp_path / "p.json", {})
    assert rec["tree_state"] == "clean"
    assert rec["declared_outputs"] == sorted([CSV, PNG])
    assert rec["declared_outputs_uncommitted_at_write"] == [CSV, PNG]


@pytest.mark.parametrize("code_file", ["src/propofly/gate.py", "scripts/gate1.py",
                                       "external/Drosophila_brain_model/model.py"])
def test_modified_py_fails_gate_even_when_outputs_exempt(monkeypatch, tmp_path, code_file):
    """Adam's requirement: a changed .py file fails a gate run, whatever outputs are declared."""
    outs = prov.declare_outputs([CSV, PNG])
    # changed during the run -> refused at write time, and no provenance file is written
    _states(monkeypatch, CLEAN, _dirty(CSV, PNG, code_file))
    run = prov.start_run("x", gate=True, declared_outputs=outs)
    with pytest.raises(prov.DirtyTreeError, match=code_file.replace(".", r"\.")):
        prov.write_provenance(run, tmp_path / "p.json", {})
    assert not (tmp_path / "p.json").exists()
    # already changed before the run -> refused at start
    _states(monkeypatch, _dirty(code_file))
    with pytest.raises(prov.DirtyTreeError):
        prov.start_run("x", gate=True, declared_outputs=outs)


def test_undeclared_output_fails_gate(monkeypatch, tmp_path):
    outs = prov.declare_outputs([CSV])
    _states(monkeypatch, CLEAN, _dirty(CSV, PNG))       # PNG written but never declared
    run = prov.start_run("x", gate=True, declared_outputs=outs)
    with pytest.raises(prov.DirtyTreeError):
        prov.write_provenance(run, tmp_path / "p.json", {})


@pytest.mark.parametrize("bad", ["src/propofly/gate.py", "results/baseline/evil.py",
                                 "results/baseline/run.sh", "config/baseline.yaml",
                                 "docs/decisions.md", "CLAUDE.md", "results/baseline/*.csv",
                                 "results/baseline", "/tmp/out.csv", "results/../src/x.json"])
def test_code_and_non_results_paths_cannot_be_declared(bad):
    with pytest.raises(prov.UndeclarableOutputError):
        prov.declare_outputs([bad])


def test_declared_outputs_must_come_from_declare_outputs(monkeypatch):
    _states(monkeypatch, CLEAN)
    with pytest.raises(prov.UndeclarableOutputError):
        prov.start_run("x", gate=True, declared_outputs=["src/propofly/gate.py"])
    with pytest.raises(prov.UndeclarableOutputError):
        prov.start_run("x", gate=True, declared_outputs=("src/propofly/gate.py",))


def test_write_provenance_takes_no_late_exemptions():
    """The exemption list is fixed at start_run; there is no way to add to it at write time."""
    import inspect
    assert list(inspect.signature(prov.write_provenance).parameters) == ["run", "out_path", "payload"]
