"""Gate 1 criterion (changed 2026-12-07, before any Phase 4 data): Welch 3 x SE for MN9 and for the
sugar GRN per-trial mean rate; the commanded-rate deficit is information only."""
import numpy as np
import pandas as pd
import pytest

from propofly import expected
from propofly.gate import commanded_deficit, welch_compare
from propofly.ids import load_neuron_ids
from propofly.readout import per_trial_rates

from conftest import REPO

SHIPPED = REPO / "external" / "Drosophila_brain_model" / "results" / "example"


def test_criteria_definition():
    g = expected.GATE1
    assert g["welch_se_multiplier"] == 3 and g["welch_ddof"] == 1
    assert "sugar_grn_per_trial_mean_rate" in g["welch_applies_to"]
    assert "mn9_per_trial_rate" in g["welch_applies_to"]
    assert "information only" in g["commanded_deficit"]


def test_welch_se_formula():
    a, b = np.array([1.0, 2, 3, 4]), np.array([2.0, 4, 6])
    r = welch_compare(a, b)
    se = np.sqrt(a.var(ddof=1) / 4 + b.var(ddof=1) / 3)
    assert r["se"] == pytest.approx(se)
    assert r["diff"] == pytest.approx(2.5 - 4.0)
    assert r["pass"] == (abs(-1.5) < 3 * se)


def test_welch_pass_and_fail_boundary():
    rng = np.random.default_rng(0)
    ref = rng.normal(100, 5, 30)
    same = rng.normal(100, 5, 30)
    assert welch_compare(same, ref)["pass"]
    far = ref + 10   # shift of 10 Hz with SE ~1.3 Hz -> z ~ 7.7
    assert not welch_compare(far, ref)["pass"]


def test_welch_refuses_degenerate_input():
    with pytest.raises(ValueError):
        welch_compare(np.ones(30), np.ones(30))   # zero variance on both sides
    with pytest.raises(ValueError):
        welch_compare([1.0], [1.0, 2.0])
    with pytest.raises(ValueError):
        welch_compare([1.0, np.nan], [1.0, 2.0])


def test_reference_200hz_deficit_is_info_only():
    """The reference GRN rate at 200 Hz is 1.6% below commanded; the deficit is reported, and the
    reference compared with itself passes the new criterion."""
    sugar = load_neuron_ids(REPO / "config" / "neurons.yaml", "v630")["sugar_grn_right"]
    df = pd.read_parquet(SHIPPED / "sugarR.parquet")
    per_trial = per_trial_rates(df, sugar, 30, 1.0).mean(axis=0)
    d = commanded_deficit(per_trial, 200)
    assert d["deficit_pct"] == pytest.approx(1.623, abs=0.01)
    assert welch_compare(per_trial, per_trial)["pass"]
