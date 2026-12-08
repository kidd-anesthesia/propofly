"""Connectome loader with int64 dtype assertions (Prompt 01, Phase 2).

Reads the neuron table and edge list that ship with the pinned reference repo. The connectome
version is always passed explicitly; there is no default.
"""
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from .ids import IdMap, read_neuron_ids

REPO = Path(__file__).resolve().parents[2]
SHIU = REPO / "external" / "Drosophila_brain_model"

# (neuron table CSV, edge parquet) per connectome version, as named in Shiu's repo @ 91bdd1e
CONNECTOME_FILES = {
    "v630": ("2023_03_23_completeness_630_final.csv", "2023_03_23_connectivity_630_final.parquet"),
    "v783": ("Completeness_783.csv", "Connectivity_783.parquet"),
}

EDGE_COLUMNS = {
    "pre_id": "Presynaptic_ID",
    "post_id": "Postsynaptic_ID",
    "pre_index": "Presynaptic_Index",
    "post_index": "Postsynaptic_Index",
    "connectivity": "Connectivity",            # synapse count
    "excitatory": "Excitatory",                # sign (+1 / -1) from the presynaptic transmitter
    "weight": "Excitatory x Connectivity",     # signed count; Shiu multiplies by w_syn
}


@dataclass(frozen=True)
class Connectome:
    version: str
    neurons: pd.DataFrame      # index = Brian index; columns: root_id (int64), completed (bool)
    idmap: IdMap
    pre_id: np.ndarray
    post_id: np.ndarray
    pre_index: np.ndarray
    post_index: np.ndarray
    connectivity: np.ndarray
    excitatory: np.ndarray
    weight: np.ndarray

    @property
    def n_neurons(self):
        return len(self.neurons)

    @property
    def n_edges(self):
        return len(self.weight)


def connectome_paths(version):
    if version not in CONNECTOME_FILES:
        raise KeyError(f"unknown connectome version {version!r}; known: {sorted(CONNECTOME_FILES)}")
    csv, parquet = CONNECTOME_FILES[version]
    return SHIU / csv, SHIU / parquet


def load_connectome(version):
    """Load one connectome version; every ID/index/weight array is asserted to be int64."""
    csv_path, parquet_path = connectome_paths(version)

    ids = read_neuron_ids(csv_path)
    completed = pd.read_csv(csv_path, index_col=0, dtype=str)["Completed"].to_numpy()
    neurons = pd.DataFrame({"root_id": ids, "completed": completed == "True"})
    assert neurons["root_id"].dtype == np.int64

    df = pd.read_parquet(parquet_path, columns=list(EDGE_COLUMNS.values()))
    arrays = {}
    for field, col in EDGE_COLUMNS.items():
        a = df[col].to_numpy()
        if a.dtype != np.int64:
            raise TypeError(f"{parquet_path.name}: column {col!r} is {a.dtype}, expected int64")
        arrays[field] = a
    del df

    return Connectome(version=version, neurons=neurons, idmap=IdMap(ids, version), **arrays)
