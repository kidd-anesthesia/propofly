"""Connectome integrity tripwires for v630 (Prompt 01, Phase 2). Expected numbers come from
src/propofly/expected.py and are never edited to make a test pass."""
import numpy as np
import pandas as pd
import pytest

from propofly import expected
from propofly.data import connectome_paths, load_connectome
from propofly.ids import load_neuron_ids
from propofly.integrity import compute_stats

from conftest import REPO

VERSION = "v630"


@pytest.fixture(scope="module")
def conn():
    return load_connectome(VERSION)


@pytest.fixture(scope="module")
def stats(conn):
    return compute_stats(conn)


@pytest.mark.parametrize("key", list(expected.V630))
def test_counts_and_sums(stats, key):
    assert stats[key] == expected.V630[key]


def test_all_arrays_int64(conn):
    for name in ("pre_id", "post_id", "pre_index", "post_index", "connectivity", "excitatory", "weight"):
        assert getattr(conn, name).dtype == np.int64, name
    assert conn.neurons["root_id"].dtype == np.int64
    assert conn.idmap.ids.dtype == np.int64


def test_edge_ids_agree_with_index_columns(conn, stats):
    assert stats["indices_in_range"]
    assert stats["pre_id_matches"] == conn.n_edges
    assert stats["post_id_matches"] == conn.n_edges


def test_no_mixed_sign_presynaptic_neurons(stats):
    assert stats["n_mixed_sign_presynaptic"] == 0, stats["mixed_sign_examples"]


def test_sugar_grns_and_mn9_present(conn):
    cfg = load_neuron_ids(REPO / "config" / "neurons.yaml", VERSION)
    assert len(cfg["sugar_grn_right"]) == 21
    assert len(conn.idmap.to_index(cfg["sugar_grn_right"])) == 21  # raises if any is missing
    assert cfg["mn9"] == expected.MN9
    assert expected.MN9 in conn.idmap


def test_index_order_matches_shiu_construction(conn):
    """Shiu builds flyid2i = {j: i for i, j in enumerate(df_comp.index)} from pd.read_csv(index_col=0).
    Our map must give the same index for every neuron."""
    csv_path, _ = connectome_paths(VERSION)
    shiu_ids = pd.read_csv(csv_path, index_col=0).index
    assert shiu_ids.dtype == np.int64
    assert np.array_equal(shiu_ids.to_numpy(), conn.idmap.ids)
