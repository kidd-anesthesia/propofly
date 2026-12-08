"""Root ID hazards (Prompt 01, Phase 2): floats, missing IDs, YAML dtypes."""
import numpy as np
import pandas as pd
import pytest

from propofly import expected
from propofly.data import connectome_paths
from propofly.ids import IdMap, load_neuron_ids

from conftest import REPO


@pytest.fixture(scope="module")
def idmap630():
    return IdMap.from_completeness_csv(connectome_paths("v630")[0], "v630")


def test_float_round_trip_breaks_ids(idmap630):
    """Documents the hazard: a root ID cast to float and back is a DIFFERENT number, and it no
    longer maps to the same neuron."""
    mn9 = expected.MN9
    mangled = int(float(mn9))
    assert mangled != mn9
    real_idx = idmap630.to_index(mn9)[0]
    assert idmap630.ids[real_idx] == mn9  # the real ID resolves and round-trips
    try:
        idx = idmap630.to_index(mangled)[0]
    except KeyError:
        idx = None
    assert idx != real_idx


def test_pandas_nan_silently_floats_ids():
    """The usual way this happens: one missing value turns a whole ID column into float64."""
    s = pd.Series([expected.MN9, None])
    assert s.dtype == np.float64
    assert int(s.iloc[0]) != expected.MN9


def test_float_input_is_refused(idmap630):
    with pytest.raises(TypeError):
        idmap630.to_index(np.array([float(expected.MN9)]))


def test_missing_id_raises_and_names_it(idmap630, capsys):
    bogus = 720575940000000001
    with pytest.raises(KeyError) as exc:
        idmap630.to_index([expected.MN9, bogus])
    assert str(bogus) in str(exc.value)
    assert str(bogus) in capsys.readouterr().out


def test_missing_ids_are_never_dropped(idmap630):
    """No partial result: one bad ID among good ones fails the whole lookup."""
    cfg = load_neuron_ids(REPO / "config" / "neurons.yaml", "v630")
    good = cfg["sugar_grn_right"]
    assert len(idmap630.to_index(good)) == 21
    with pytest.raises(KeyError):
        idmap630.to_index(np.append(good, np.int64(720575940000000001)))


def test_known_absent_sugar_id_raises_in_v783():
    """CLAUDE.md known fact: sugar GRN 720575940620900446 is ABSENT in v783. Quietly skipping
    it would stimulate 20 neurons instead of 21; the map must raise instead."""
    idmap783 = IdMap.from_completeness_csv(connectome_paths("v783")[0], "v783")
    assert len(idmap783) == 138_639
    cfg = load_neuron_ids(REPO / "config" / "neurons.yaml", "v630")
    with pytest.raises(KeyError) as exc:
        idmap783.to_index(cfg["sugar_grn_right"])
    assert str(expected.SUGAR_ID_ABSENT_IN_V783) in str(exc.value)
    assert expected.MN9 in idmap783


def test_index_to_id_round_trip(idmap630):
    idx = np.arange(0, len(idmap630), 997, dtype=np.int64)
    assert np.array_equal(idmap630.to_index(idmap630.to_id(idx)), idx)
    with pytest.raises(IndexError):
        idmap630.to_id([len(idmap630)])


def test_yaml_ids_load_as_int64():
    cfg = load_neuron_ids(REPO / "config" / "neurons.yaml", "v630")
    assert cfg["sugar_grn_right"].dtype == np.int64
    assert isinstance(cfg["mn9"], np.int64)
    assert cfg["mn9"] == expected.MN9


def test_unquoted_yaml_ids_are_refused(tmp_path):
    p = tmp_path / "bad.yaml"
    p.write_text("v630:\n  mn9: 720575940660219265\n")
    with pytest.raises(TypeError):
        load_neuron_ids(p, "v630")
