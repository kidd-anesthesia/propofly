"""Readout tripwires (Prompt 01, Phase 3): golden numbers from Shiu's shipped outputs, zero-filling,
and inputs that would otherwise be silently miscounted."""
import numpy as np
import pandas as pd
import pytest

from propofly import expected
from propofly.ids import load_neuron_ids
from propofly.readout import per_trial_rate, per_trial_rates, summary

from conftest import REPO

SHIPPED = REPO / "external" / "Drosophila_brain_model" / "results" / "example"
N_RUN, T_RUN_S = expected.GOLDEN_N_RUN, expected.GOLDEN_T_RUN_S
MN9 = expected.MN9
OTHER = 720575940624963786  # a sugar GRN, used as "some other neuron" in synthetic tables


@pytest.fixture(scope="module")
def ids():
    return load_neuron_ids(REPO / "config" / "neurons.yaml", "v630")


def _spikes(rows, exp_name="synthetic"):
    df = pd.DataFrame(rows, columns=["t", "trial", "flywire_id"])
    df = df.astype({"t": np.float64, "trial": np.int64, "flywire_id": np.int64})
    df["exp_name"] = exp_name
    return df


# ---------------------------------------------------------------- golden numbers
@pytest.mark.parametrize("fname", list(expected.GOLDEN))
def test_golden_mn9(fname):
    exp = expected.GOLDEN[fname]
    s = summary(per_trial_rate(pd.read_parquet(SHIPPED / fname), MN9, N_RUN, T_RUN_S))
    assert s["n"] == N_RUN
    assert round(s["mean"], 1) == exp["mn9_mean"]
    assert round(s["sd"], 1) == exp["mn9_sd"]


@pytest.mark.parametrize("fname", list(expected.GOLDEN))
def test_golden_sugar_grn_rate(fname, ids):
    exp = expected.GOLDEN[fname]
    r = per_trial_rates(pd.read_parquet(SHIPPED / fname), ids["sugar_grn_right"], N_RUN, T_RUN_S)
    assert r.shape == (21, N_RUN)
    assert round(float(r.mean())) == exp["sugar_mean_approx"]


def test_200hz_file_not_made_at_code_default(ids):
    r = per_trial_rates(pd.read_parquet(SHIPPED / "sugarR.parquet"), ids["sugar_grn_right"], N_RUN, T_RUN_S)
    m = float(r.mean())
    assert abs(m - 200) < abs(m - expected.SHIU_DEFAULT_R_POI_HZ)


# ---------------------------------------------------------------- zero-filling
def test_never_firing_neuron_gives_zeros_not_empty():
    df = _spikes([(0.1, t, OTHER) for t in range(N_RUN)])
    r = per_trial_rate(df, MN9, N_RUN, T_RUN_S)
    assert r.shape == (N_RUN,)
    assert np.array_equal(r, np.zeros(N_RUN))
    assert not np.isnan(r).any()
    assert summary(r) == {"mean": 0.0, "sd": 0.0, "sd_ddof": 0, "n": N_RUN}


def test_empty_spike_table_gives_zeros():
    r = per_trial_rate(_spikes([]), MN9, N_RUN, T_RUN_S)
    assert np.array_equal(r, np.zeros(N_RUN))


def test_partial_trials_are_zero_filled():
    # MN9 fires 3 spikes in trial 2 and 5 spikes in trial 7 only; a 2 s trial halves the rate
    rows = [(0.1 * k, 2, MN9) for k in range(3)] + [(0.1 * k, 7, MN9) for k in range(5)]
    rows += [(0.5, 0, OTHER)]
    r = per_trial_rate(_spikes(rows), MN9, 10, 2.0)
    expected_r = np.zeros(10)
    expected_r[2], expected_r[7] = 1.5, 2.5
    assert np.array_equal(r, expected_r)
    assert summary(r)["mean"] == pytest.approx(0.4)
    assert summary(r)["sd"] == pytest.approx(np.std(expected_r, ddof=0))


def test_last_trial_with_no_spikes_still_counted():
    """A trailing silent trial must not shorten the array (n_run sets the length, not the data)."""
    r = per_trial_rate(_spikes([(0.1, 0, MN9)]), MN9, N_RUN, T_RUN_S)
    assert len(r) == N_RUN and r[-1] == 0.0


# ---------------------------------------------------------------- tripwires
def test_one_based_trials_raise():
    with pytest.raises(ValueError, match="trial"):
        per_trial_rate(_spikes([(0.1, N_RUN, MN9)]), MN9, N_RUN, T_RUN_S)


def test_spike_times_in_ms_raise():
    with pytest.raises(ValueError, match="units"):
        per_trial_rate(_spikes([(350.0, 0, MN9)]), MN9, N_RUN, T_RUN_S)


def test_mixed_experiments_raise():
    df = pd.concat([_spikes([(0.1, 0, MN9)], "a"), _spikes([(0.1, 0, MN9)], "b")])
    with pytest.raises(ValueError, match="mixes"):
        per_trial_rate(df, MN9, N_RUN, T_RUN_S)


def test_float_ids_raise():
    df = _spikes([(0.1, 0, MN9)])
    with pytest.raises(TypeError):
        per_trial_rate(df, float(MN9), N_RUN, T_RUN_S)
    df["flywire_id"] = df["flywire_id"].astype(np.float64)
    with pytest.raises(TypeError):
        per_trial_rate(df, MN9, N_RUN, T_RUN_S)


def test_summary_refuses_nan_or_empty():
    with pytest.raises(ValueError):
        summary(np.array([1.0, np.nan]))
    with pytest.raises(ValueError):
        summary(np.array([]))
