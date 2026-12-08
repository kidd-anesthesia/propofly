"""Root ID <-> Brian index mapping. The ONLY place this conversion happens (CLAUDE.md rule 4).

Brian index = row order of the connectome's completeness CSV, exactly as Shiu's code builds it
(`flyid2i = {j: i for i, j in enumerate(df_comp.index)}` in model.py).

Rules enforced here:
- Root IDs are int64. Floats are refused outright: a 19-digit ID does not survive a float round trip.
- Unknown IDs raise KeyError naming every offending ID. Nothing is ever skipped or filtered.
- YAML stores IDs as strings; `load_neuron_ids` refuses anything else.
"""
from pathlib import Path

import numpy as np
import pandas as pd
import yaml


def read_neuron_ids(completeness_csv):
    """Root IDs in Brian-index order, as int64, read without ever passing through float."""
    df = pd.read_csv(completeness_csv, index_col=0, dtype=str)
    ids = np.array([int(s) for s in df.index], dtype=np.int64)
    assert ids.dtype == np.int64
    if len(np.unique(ids)) != len(ids):
        raise ValueError(f"{completeness_csv}: duplicate root IDs in neuron table")
    return ids


def _as_int64_array(values, what):
    arr = np.asarray(values)
    if arr.ndim == 0:
        arr = arr.reshape(1)
    if arr.dtype.kind == "f":
        raise TypeError(f"{what} must be int64, got float ({arr.dtype}); "
                        "a float cannot hold a 19-digit root ID exactly")
    if arr.dtype.kind not in "iu":
        raise TypeError(f"{what} must be int64, got {arr.dtype}")
    return arr.astype(np.int64)


class IdMap:
    """Bidirectional root ID <-> Brian index map for one connectome version."""

    def __init__(self, neuron_ids, version):
        ids = _as_int64_array(neuron_ids, "neuron_ids")
        if len(np.unique(ids)) != len(ids):
            raise ValueError("duplicate root IDs")
        self.version = version
        self.ids = ids                                         # index -> root ID
        self._index = {int(r): i for i, r in enumerate(ids)}   # root ID -> index

    @classmethod
    def from_completeness_csv(cls, path, version):
        return cls(read_neuron_ids(path), version)

    def __len__(self):
        return len(self.ids)

    def __contains__(self, root_id):
        return int(root_id) in self._index

    def to_index(self, root_ids):
        """Root IDs -> Brian indices (int64 array). Raises KeyError listing every unknown ID."""
        arr = _as_int64_array(root_ids, "root_ids")
        missing = [int(r) for r in arr if int(r) not in self._index]
        if missing:
            msg = f"{len(missing)} root ID(s) not in connectome {self.version}: {missing}"
            print("ERROR:", msg)
            raise KeyError(msg)
        return np.array([self._index[int(r)] for r in arr], dtype=np.int64)

    def to_id(self, indices):
        """Brian indices -> root IDs (int64 array). Raises IndexError for out-of-range indices."""
        arr = _as_int64_array(indices, "indices")
        bad = arr[(arr < 0) | (arr >= len(self.ids))]
        if len(bad):
            raise IndexError(f"Brian indices out of range 0..{len(self.ids) - 1}: {bad.tolist()}")
        return self.ids[arr]


def load_neuron_ids(yaml_path, version):
    """Load config/neurons.yaml for one version. IDs must be strings in the YAML; returns int64.

    Returns a dict: each list entry becomes an int64 array, each scalar entry an np.int64.
    """
    cfg = yaml.safe_load(Path(yaml_path).read_text())
    if version not in cfg:
        raise KeyError(f"{yaml_path}: no section for connectome version {version!r}")
    out = {}
    for name, val in cfg[version].items():
        items = val if isinstance(val, list) else [val]
        for s in items:
            if not isinstance(s, str):
                raise TypeError(f"{yaml_path}: {version}.{name} has {s!r} ({type(s).__name__}); "
                                "root IDs must be quoted strings in YAML")
        arr = np.array([int(s) for s in items], dtype=np.int64)
        assert arr.dtype == np.int64
        out[name] = arr if isinstance(val, list) else arr[0]
    return out
