"""Phase 4 runner pieces that can be tested without a full-brain simulation."""
import importlib.util

import numpy as np
import pytest

from propofly import run as R
from propofly.trial_worker import load_checkpoint, run_one, save_checkpoint
from propofly.data import REPO


def _res(idx, t, **meta):
    return {"idx": np.asarray(idx, dtype=np.int64), "t": np.asarray(t, dtype=np.float64),
            "meta": {"trial": 0, "seed": 1, "param_hash": "h", "repo_commit": "c", **meta}}


def test_same_spikes_ignores_order_but_not_values():
    a = _res([1, 2, 2], [0.1, 0.2, 0.3])
    assert R.same_spikes(a, _res([2, 1, 2], [0.3, 0.1, 0.2]))
    assert not R.same_spikes(a, _res([1, 2, 2], [0.1, 0.2, 0.30000000001]))
    assert not R.same_spikes(a, _res([1, 2], [0.1, 0.2]))
    assert not R.same_spikes(a, _res([1, 3, 2], [0.1, 0.2, 0.3]))


def test_checkpoint_roundtrip_is_exact_and_atomic(tmp_path):
    res = _res([5, 7], [0.0001, 0.9999], sim_wall_s=1.5)
    p = tmp_path / "trial_000.npz"
    save_checkpoint(p, res)
    back = load_checkpoint(p)
    assert back["idx"].dtype == np.int64
    assert np.array_equal(back["idx"], res["idx"]) and np.array_equal(back["t"], res["t"])
    assert back["meta"] == res["meta"]
    assert [f.name for f in tmp_path.iterdir()] == ["trial_000.npz"]     # no temp file left


def test_checkpoint_from_another_run_is_rejected():
    plan = {"seeds": [11, 12], "param_hash": "h"}
    ok = {"meta": {"trial": 1, "seed": 12, "param_hash": "h", "repo_commit": "c"}}
    assert R._checkpoint_ok(ok, plan, 1, "c")
    for k, v in (("seed", 99), ("param_hash", "x"), ("repo_commit", "d"), ("trial", 0)):
        bad = {"meta": {**ok["meta"], k: v}}
        assert not R._checkpoint_ok(bad, plan, 1, "c"), k


def test_experiment_name_depends_on_every_input():
    p = R.build_params(100, 30, 1000)
    base = R.experiment_name("x", p, "v630", "s", [1, 2], [7])
    assert base == R.experiment_name("x", R.build_params(100, 30, 1000), "v630", "s", [1, 2], [7])
    for other in (R.experiment_name("x", R.build_params(200, 30, 1000), "v630", "s", [1, 2], [7]),
                  R.experiment_name("x", p, "v783", "s", [1, 2], [7]),
                  R.experiment_name("x", p, "v630", "t", [1, 2], [7]),
                  R.experiment_name("x", p, "v630", "s", [1, 3], [7]),
                  R.experiment_name("x", p, "v630", "s", [1, 2], [8])):
        assert other[1] != base[1]


def test_build_params_never_touches_default_params():
    model = R.import_shiu_model()
    before = R.params_as_text(model.default_params)
    p = R.build_params(200, 5, 500)
    assert str(p["r_poi"]) == "200. Hz" and p["n_run"] == 5
    assert R.params_as_text(model.default_params) == before


def test_worker_refuses_params_that_differ_from_the_plan():
    spec = {"r_poi_hz": 100, "n_run": 30, "t_run_ms": 1000, "params_text": {"r_poi": "150. Hz"},
            "seed": 1, "exc": [], "path_comp": "", "path_con": "", "trial": 0, "param_hash": "h",
            "repo_commit": "c", "exp_name": "x"}
    with pytest.raises(RuntimeError, match="differ"):
        run_one(spec)


def _pipeline():
    spec = importlib.util.spec_from_file_location("phase4_pipeline", REPO / "scripts" / "phase4_pipeline.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_n_proc_rule():
    pipe = _pipeline()
    assert pipe.MEMORY_BUDGET_MB == 12 * 1024 and pipe.MAX_N_PROC == 4
    assert pipe.choose_n_proc(2500) == (4, 4)        # capped by cores
    assert pipe.choose_n_proc(4000) == (3, 3)
    assert pipe.choose_n_proc(6200) == (1, 1)
    assert pipe.choose_n_proc(13000)[0] == 0          # cannot fit one worker -> pipeline stops


def test_default_n_proc_is_3_and_never_exceeds_memory_rule():
    import yaml
    assert yaml.safe_load((REPO / "config" / "compute.yaml").read_text())["n_proc"] == 3
    pipe = _pipeline()
    assert pipe.choose_n_proc(3063, 3) == (3, 4)
    assert pipe.choose_n_proc(5000, 3) == (2, 2)      # memory rule still wins when tighter


def test_gate1_experiment_names_unchanged_by_perturbation_support():
    """perturbation=None must hash exactly as before, so Gate 1 names/paths still resolve."""
    import importlib.util
    import yaml
    spec = importlib.util.spec_from_file_location("run_baseline", REPO / "scripts" / "run_baseline.py")
    rb = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(rb)
    cfg = yaml.safe_load((REPO / "config" / "baseline.yaml").read_text())
    assert rb.plan_from_config(cfg, 100)["exp_name"] == "sugarR_100Hz__8a194ba97f"
    assert rb.plan_from_config(cfg, 200)["exp_name"] == "sugarR_200Hz__b8c9b54094"


def test_perturbation_spec_is_explicit_and_hashed():
    p = R.build_params(100, 30, 1000)
    base = R.experiment_name("x", p, "v630", "s", [1], [7])
    k1 = R.experiment_name("x", p, "v630", "s", [1], [7], {"mask": "inhibitory", "k": 1, "mask_seed": None})
    k2 = R.experiment_name("x", p, "v630", "s", [1], [7], {"mask": "inhibitory", "k": 2, "mask_seed": None})
    assert len({base[1], k1[1], k2[1]}) == 3
    for bad in ({"mask": "inhibitory", "k": 2}, {"mask": "random_edge", "k": 2, "mask_seed": None},
                {"mask": "inhibitory", "k": 2, "mask_seed": 3}, {"mask": "all", "k": 2, "mask_seed": None}):
        with pytest.raises(ValueError):
            R.check_perturbation(bad)
