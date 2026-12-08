"""Connectome integrity statistics (Prompt 01, Phase 2). Computes numbers only; the expected
values live in expected.py and the comparison happens in tests/ and scripts/verify_data.py.
"""
import numpy as np


def compute_stats(conn):
    w = conn.weight
    n = conn.n_neurons
    ids = conn.idmap.ids

    in_range = bool(((conn.pre_index >= 0) & (conn.pre_index < n)
                     & (conn.post_index >= 0) & (conn.post_index < n)).all())
    # ID columns vs. the neuron table looked up through the index columns
    pre_match = int((ids[conn.pre_index] == conn.pre_id).sum()) if in_range else -1
    post_match = int((ids[conn.post_index] == conn.post_id).sum()) if in_range else -1

    # sign consistency per presynaptic neuron (Dale's principle as encoded in the data)
    n_pos_out = np.bincount(conn.pre_index[w > 0], minlength=n)
    n_neg_out = np.bincount(conn.pre_index[w < 0], minlength=n)
    mixed = np.flatnonzero((n_pos_out > 0) & (n_neg_out > 0))

    # extra consistency checks (not in the prompt; reported for information)
    pair_key = conn.pre_index * np.int64(n) + conn.post_index
    n_unique_pairs = len(np.unique(pair_key))

    return {
        "n_neurons": n,
        "n_edges": conn.n_edges,
        "n_negative": int((w < 0).sum()),
        "n_positive": int((w > 0).sum()),
        "n_zero": int((w == 0).sum()),
        "sum_positive": int(w[w > 0].sum()),
        "sum_negative": int(w[w < 0].sum()),
        "indices_in_range": in_range,
        "pre_id_matches": pre_match,
        "post_id_matches": post_match,
        "n_mixed_sign_presynaptic": len(mixed),
        "mixed_sign_examples": ids[mixed[:5]].tolist(),
        "n_presynaptic_neurons": int(((n_pos_out + n_neg_out) > 0).sum()),
        "n_inhibitory_presynaptic": int((n_neg_out > 0).sum()),
        # extras
        "excitatory_values": sorted(np.unique(conn.excitatory).tolist()),
        "weight_equals_sign_times_count": bool((w == conn.excitatory * conn.connectivity).all()),
        "min_connectivity": int(conn.connectivity.min()),
        "n_self_loops": int((conn.pre_index == conn.post_index).sum()),
        "n_duplicate_pre_post_pairs": conn.n_edges - n_unique_pairs,
        "n_incomplete_neurons": int((~conn.neurons["completed"]).sum()),
    }
