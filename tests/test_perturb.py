"""Prompt 02, Phase 1 tests 1-7: perturbation purity, counts, synapse order, toy known-answer,
random-edge mask, neuron-order permutation. No full-brain simulation here."""
import numpy as np
import pandas as pd
import pytest

from propofly import perturb as P
from propofly.data import connectome_paths



@pytest.fixture(scope="module")
def v630():
    comp_path, con_path = connectome_paths("v630")
    comp = pd.read_csv(comp_path, index_col=0)
    con = pd.read_parquet(con_path, columns=[P.PRE_COL, P.POST_COL, P.WEIGHT_COL])
    w = con[P.WEIGHT_COL].to_numpy()
    w.setflags(write=False)
    return comp, con, w


# ---------------------------------------------------------------- 1 + 2: purity, no compounding
def test_1_purity_pristine_checksum_unchanged(v630):
    _, _, w = v630
    sha0 = P.sha256_array(w)
    mask = P.inhibitory_mask(w)
    for k in (1, 2, 4, 2, 1):
        out = P.scale_weights(w, mask, k)
        P.condition_log(w, out, mask, k, "inhibitory", pristine_sha=sha0)   # raises if pristine changed
        assert P.sha256_array(w) == sha0


def test_1_scale_weights_never_writes_input():
    w = np.array([3, -2, 5, -7], dtype=np.int64)
    before = w.copy()
    out = P.scale_weights(w, w < 0, 4)
    assert np.array_equal(w, before) and out is not w and not np.shares_memory(out, w)


def test_2_no_compounding_and_k1_is_pristine(v630):
    _, _, w = v630
    mask = P.inhibitory_mask(w)
    seq = [P.scale_weights(w, mask, k) for k in (1, 2, 4, 2, 1)]
    for k, got in zip((1, 2, 4, 2, 1), seq):
        assert np.array_equal(got, P.scale_weights(w, P.inhibitory_mask(w), k))   # fresh each time
    last = seq[-1]
    pristine64 = w.astype(np.float64)
    assert last.dtype == np.float64
    assert last.tobytes() == pristine64.tobytes()            # bit for bit (as float64)
    assert np.array_equal(last.astype(np.int64), w)          # and every value is the original integer
    assert np.array_equal(seq[1], seq[3])                    # k=2 before and after k=4: identical


def test_mask_comes_from_pristine_not_scaled():
    w = np.array([4, -1, -3], dtype=np.int64)
    # a mask recomputed from scaled weights would be the same set here, but must be computed from
    # pristine: k = 0 makes scaled weights 0, and a mask from those would select nothing
    scaled = P.scale_weights(w, P.inhibitory_mask(w), 0)
    assert P.inhibitory_mask(scaled).sum() == 0
    assert P.inhibitory_mask(w).sum() == 2


# ---------------------------------------------------------------- 3: counts on v630
def test_3_inhibitory_mask_counts_on_v630(v630):
    _, _, w = v630
    mask = P.inhibitory_mask(w)
    assert int(mask.sum()) == 5_886_646
    for k in (0.5, 2, 8):
        out = P.scale_weights(w, mask, k)
        log = P.condition_log(w, out, mask, k, "inhibitory")
        assert log["n_edges_in_mask"] == 5_886_646 and log["n_edges_value_changed"] == 5_886_646
        assert log["excitatory_sum_scaled"] == log["excitatory_sum_pristine"] == 31_462_331
        assert int(out[out > 0].sum()) == 31_462_331                     # to the integer
        assert np.isclose(log["inhibitory_sum_scaled"], -21_331_308 * k, rtol=1e-12)


def test_condition_log_catches_a_bad_scaling():
    w = np.array([4, -1, -3], dtype=np.int64)
    mask = P.inhibitory_mask(w)
    bad = P.scale_weights(w, mask, 2)
    bad[0] = 5                                                            # excitatory edge touched
    with pytest.raises(AssertionError):
        P.condition_log(w, bad, mask, 2, "inhibitory")
    with pytest.raises(P.PristineChangedError):
        P.condition_log(w, P.scale_weights(w, mask, 2), mask, 2, "inhibitory", pristine_sha="0" * 64)


# ---------------------------------------------------------------- toy network (tests 4 and 5)
TOY_E, TOY_I = 120, 15      # synapse counts: exc source -> target, inh source -> target


def _write_toy(d, rows=None):
    comp = pd.DataFrame({"Completed": [True] * 3}, index=pd.Index([101, 102, 103], dtype=np.int64))
    comp.to_csv(d / "comp.csv")
    con = pd.DataFrame({"Presynaptic_ID": [101, 102], "Postsynaptic_ID": [103, 103],
                        "Presynaptic_Index": [0, 1], "Postsynaptic_Index": [2, 2],
                        "Connectivity": [TOY_E, TOY_I], "Excitatory": [1, -1],
                        "Excitatory x Connectivity": [TOY_E, -TOY_I]})
    if rows is not None:
        con = con.iloc[rows].reset_index(drop=True)
    con.to_parquet(d / "con.parquet")
    return str(d / "comp.csv"), str(d / "con.parquet")


@pytest.fixture(scope="module")
def toy(tmp_path_factory):
    import brian2

    from propofly.run import build_params, import_shiu_model
    brian2.prefs.codegen.target = "cython"
    d = tmp_path_factory.mktemp("toy")
    comp, con = _write_toy(d)
    return import_shiu_model(), build_params(100, 1, 1000), comp, con, d


def _run(toy, k, seed=7):
    import brian2

    from propofly.trial_worker import run_trial_perturbed
    model, params, comp, con, _ = toy
    brian2.seed(seed)
    spk, cond = run_trial_perturbed(model, [0, 1], comp, con, params,
                                    {"mask": "inhibitory", "k": k, "mask_seed": None})
    return {i: np.asarray(t / brian2.second) for i, t in spk.items()}, cond


def test_4_synapse_order_check_fails_loudly(toy, monkeypatch):
    """Brian is built from a PERMUTED edge table while the override reads the original one:
    exactly the silent-mismatch case. The worker must refuse before assigning any weight."""
    from propofly.trial_worker import run_trial_perturbed
    model, params, comp, _, d = toy
    perm_dir = d / "perm"
    perm_dir.mkdir(exist_ok=True)
    _, con_perm = _write_toy(perm_dir, rows=[1, 0])
    original = model.create_model
    monkeypatch.setattr(model, "create_model", lambda c, _con, p: original(c, con_perm, p))
    with pytest.raises(P.SynapseOrderError, match="differs from the edge table"):
        run_trial_perturbed(model, [0, 1], comp, str(d / "con.parquet"), params,
                            {"mask": "inhibitory", "k": 2.0, "mask_seed": None})


def test_4_synapse_order_check_unit():
    class Syn:
        i = np.array([0, 1, 2])
        j = np.array([5, 5, 6])
    assert P.check_synapse_order(Syn, [0, 1, 2], [5, 5, 6]) == 3
    with pytest.raises(P.SynapseOrderError):
        P.check_synapse_order(Syn, [1, 0, 2], [5, 5, 6])
    with pytest.raises(P.SynapseOrderError):
        P.check_synapse_order(Syn, [0, 1], [5, 5])


def test_5_toy_known_answer(toy):
    import brian2
    model, params, comp, con, _ = toy
    brian2.seed(7)
    ref = {i: np.asarray(t / brian2.second) for i, t in model.run_trial([0, 1], [], [], comp, con, params).items()}
    k1, cond = _run(toy, 1.0)
    assert ref.keys() == k1.keys() and all(np.array_equal(ref[i], k1[i]) for i in ref)   # exact
    assert cond["n_synapses_order_checked"] == 2
    rates = [len(_run(toy, k)[0].get(2, [])) for k in (1, 2, 4, 8)]
    assert rates[0] > 0
    assert all(a > b for a, b in zip(rates, rates[1:])), rates                           # strictly decreasing
    # the sources are only Poisson-driven, so their spikes must not depend on k
    assert np.array_equal(_run(toy, 8)[0][0], k1[0]) and np.array_equal(_run(toy, 8)[0][1], k1[1])


# ---------------------------------------------------------------- 6: random-edge mask
def test_6_random_edge_mask(v630):
    _, _, w = v630
    m1 = P.make_mask("random_edge", w, seed=11)
    assert int(m1.sum()) == 5_886_646
    assert np.array_equal(m1, P.make_mask("random_edge", w, seed=11))      # same seed, same draw
    m2 = P.make_mask("random_edge", w, seed=12)
    assert int(m2.sum()) == 5_886_646 and not np.array_equal(m1, m2)
    # uniform regardless of sign: the inhibitory fraction of the draw matches the population's
    p = 5_886_646 / len(w)
    frac = (w[m1] < 0).mean()
    se = np.sqrt(p * (1 - p) / m1.sum())
    assert abs(frac - p) < 5 * se, (frac, p)
    with pytest.raises(ValueError):
        P.make_mask("random_edge", w, seed=None)
    with pytest.raises(ValueError):
        P.make_mask("inhibitory", w, seed=3)


# ---------------------------------------------------------------- 7: neuron-order permutation
def test_7_permutation_preserves_every_edge_triple(v630):
    comp, con, _ = v630
    new_comp, new_con, perm = P.permute_neuron_order(comp, con, seed=2026)
    assert not np.array_equal(perm, np.arange(len(comp)))
    assert (new_con[P.PRE_COL].to_numpy() != con[P.PRE_COL].to_numpy()).any()
    before, after = P.edge_triples(comp, con), P.edge_triples(new_comp, new_con)
    assert before.equals(after)                                              # every (pre, post, w)
    assert sorted(new_comp.index) == sorted(comp.index)
    again = P.permute_neuron_order(comp, con, seed=2026)[2]
    assert np.array_equal(perm, again)                                       # recorded seed reproduces
