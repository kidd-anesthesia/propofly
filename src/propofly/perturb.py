"""Anesthetic-like perturbations: synaptic gain on a masked set of edges (Prompt 02, Phase 1).

Design (docs/stage2_preregistration.md): w'_ij = k * w_ij for edges in a mask computed from the
PRISTINE weights. Weights are in synapse-count units (the parquet column
'Excitatory x Connectivity'); Shiu's model multiplies them by w_syn when assigning to Brian.

Rules enforced here:
- scale_weights is pure: returns a new float64 array; the pristine array is never modified (rule 6).
- Masks come from the pristine weights only (inhibitory = pristine < 0), never from scaled weights.
- check_synapse_order: Brian's syn.i / syn.j must equal the parquet pre/post indices element by
  element before any weight is assigned (otherwise the wrong synapses would be scaled silently).
- condition_log: k, mask, edges modified, unmasked sum (must equal pristine exactly), masked sum
  (must equal pristine x k to float tolerance), SHA-256 of the pristine array (must never change).
"""
import hashlib

import numpy as np
import pandas as pd

MASKS = ("inhibitory", "random_edge")
WEIGHT_COL, PRE_COL, POST_COL = "Excitatory x Connectivity", "Presynaptic_Index", "Postsynaptic_Index"


class SynapseOrderError(RuntimeError):
    """Brian's synapse order differs from the edge table: weights would land on wrong synapses."""


class PristineChangedError(RuntimeError):
    """The pristine weight array changed (in-place mutation somewhere)."""


def sha256_array(a):
    a = np.ascontiguousarray(a)
    return hashlib.sha256(a.dtype.str.encode() + str(a.shape).encode() + a.tobytes()).hexdigest()


# ---------------------------------------------------------------- masks (from pristine weights only)
def inhibitory_mask(w_pristine):
    return np.asarray(w_pristine) < 0


def random_edge_mask(n_edges, n_select, seed):
    """Exactly n_select edges, chosen uniformly without regard to sign, from a recorded seed."""
    rng = np.random.default_rng(int(seed))
    idx = rng.choice(int(n_edges), size=int(n_select), replace=False)
    mask = np.zeros(int(n_edges), dtype=bool)
    mask[idx] = True
    return mask


def make_mask(name, w_pristine, seed=None):
    if name == "inhibitory":
        if seed is not None:
            raise ValueError("the inhibitory mask takes no seed")
        return inhibitory_mask(w_pristine)
    if name == "random_edge":
        if seed is None:
            raise ValueError("the random-edge mask needs a recorded seed")
        return random_edge_mask(len(w_pristine), int(inhibitory_mask(w_pristine).sum()), seed)
    raise ValueError(f"unknown mask {name!r}; known: {MASKS}")


# ---------------------------------------------------------------- scaling
def scale_weights(w_pristine, mask, k):
    """New float64 array: k * w where mask, w elsewhere. Never modifies w_pristine."""
    w_pristine = np.asarray(w_pristine)
    mask = np.asarray(mask, dtype=bool)
    if mask.shape != w_pristine.shape:
        raise ValueError(f"mask shape {mask.shape} != weights shape {w_pristine.shape}")
    k = float(k)
    if not np.isfinite(k) or k < 0:
        raise ValueError(f"gain k must be finite and >= 0, got {k}")
    out = w_pristine.astype(np.float64, copy=True)
    out[mask] = out[mask] * k
    return out


def condition_log(w_pristine, w_scaled, mask, k, mask_name, mask_seed=None, pristine_sha=None):
    """Checks + record for one condition. Raises if any invariant fails."""
    sha = sha256_array(w_pristine)
    if pristine_sha is not None and sha != pristine_sha:
        raise PristineChangedError(f"pristine weights changed: {sha} != {pristine_sha}")
    wp = np.asarray(w_pristine, dtype=np.float64)
    unmasked_p, unmasked_s = wp[~mask].sum(), w_scaled[~mask].sum()
    masked_p, masked_s = wp[mask].sum(), w_scaled[mask].sum()
    if unmasked_s != unmasked_p:
        raise AssertionError(f"unmasked weight sum changed: {unmasked_s} != {unmasked_p}")
    if not np.isclose(masked_s, masked_p * k, rtol=1e-12, atol=0):
        raise AssertionError(f"masked weight sum {masked_s} != pristine {masked_p} x k {k}")
    pos, neg = w_scaled > 0, w_scaled < 0
    if mask_name == "inhibitory" and w_scaled[pos].sum() != wp[wp > 0].sum():
        raise AssertionError("inhibitory mask changed the excitatory weight sum")
    return {
        "k": float(k), "mask": mask_name, "mask_seed": mask_seed,
        "n_edges": int(len(w_pristine)), "n_edges_in_mask": int(mask.sum()),
        "n_edges_value_changed": int((w_scaled != wp).sum()),
        "excitatory_sum_pristine": float(wp[wp > 0].sum()), "excitatory_sum_scaled": float(w_scaled[pos].sum()),
        "inhibitory_sum_pristine": float(wp[wp < 0].sum()), "inhibitory_sum_scaled": float(w_scaled[neg].sum()),
        "unmasked_sum_unchanged": True, "masked_sum_equals_pristine_times_k": True,
        "pristine_sha256": sha,
    }


# ---------------------------------------------------------------- Brian synapse order
def check_synapse_order(syn, pre_index, post_index):
    """Brian's syn.i / syn.j must equal the edge table's indices, element by element."""
    bi, bj = np.asarray(syn.i[:]), np.asarray(syn.j[:])
    pre, post = np.asarray(pre_index), np.asarray(post_index)
    if bi.shape != pre.shape or bj.shape != post.shape:
        raise SynapseOrderError(f"Brian has {bi.size} synapses, edge table has {pre.size} edges")
    bad = np.flatnonzero((bi != pre) | (bj != post))
    if bad.size:
        raise SynapseOrderError(
            f"Brian synapse order differs from the edge table at {bad.size} of {bi.size} synapses "
            f"(first at {bad[0]}: Brian {bi[bad[0]]}->{bj[bad[0]]}, table {pre[bad[0]]}->{post[bad[0]]}); "
            "refusing to assign weights")
    return int(bi.size)


# ---------------------------------------------------------------- neuron-order permutation (control V2)
def permute_neuron_order(comp_df, con_df, seed):
    """Shuffle the neuron table's row order and remap every Brian index in the edge table.

    comp_df: Shiu's completeness table (index = root ID, row position = Brian index).
    con_df: edge table with Presynaptic_Index / Postsynaptic_Index (and IDs, weights).
    Returns (new_comp_df, new_con_df, perm) with perm[new_position] = old_position.
    The edge rows keep their order; only the index columns change.
    """
    n = len(comp_df)
    perm = np.random.default_rng(int(seed)).permutation(n)
    new_pos_of_old = np.empty(n, dtype=np.int64)
    new_pos_of_old[perm] = np.arange(n, dtype=np.int64)
    new_comp = comp_df.iloc[perm]
    new_con = con_df.copy()
    new_con[PRE_COL] = new_pos_of_old[con_df[PRE_COL].to_numpy()]
    new_con[POST_COL] = new_pos_of_old[con_df[POST_COL].to_numpy()]
    return new_comp, new_con, perm


def edge_triples(comp_df, con_df):
    """(pre root ID, post root ID, weight) per edge, with IDs looked up via the Brian indices."""
    ids = comp_df.index.to_numpy(dtype=np.int64)
    return pd.DataFrame({"pre": ids[con_df[PRE_COL].to_numpy()], "post": ids[con_df[POST_COL].to_numpy()],
                         "w": con_df[WEIGHT_COL].to_numpy()})
