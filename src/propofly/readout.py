"""Per-trial firing-rate readout, zero-filled (CLAUDE.md rule 5).

Input: a spike table in Shiu's output format (columns t [s], trial, flywire_id, exp_name),
one experiment per table. A neuron that never spikes in a trial has rate 0.0 for that trial; a
neuron that never spikes at all gets an all-zero array. Never missing, never NaN.

Tripwires: inputs that would otherwise be silently miscounted raise instead:
- trial numbers outside 0..n_run-1 (e.g. 1-based trials, or n_run set too small)
- spike times outside [0, t_run_s] (e.g. milliseconds passed as seconds, wrong duration)
- more than one exp_name in the table (two experiments mixed together)
- non-int64 IDs (float IDs can't be told apart; see tests/test_ids.py)
"""
import numpy as np

REQUIRED_COLUMNS = ("t", "trial", "flywire_id")


def _check_table(spikes_df, n_run, t_run_s):
    missing = [c for c in REQUIRED_COLUMNS if c not in spikes_df.columns]
    if missing:
        raise KeyError(f"spike table lacks columns {missing}")
    if spikes_df["flywire_id"].dtype != np.int64:
        raise TypeError(f"spike table flywire_id is {spikes_df['flywire_id'].dtype}, expected int64")
    if spikes_df["trial"].dtype.kind not in "iu":
        raise TypeError(f"spike table trial is {spikes_df['trial'].dtype}, expected integer")
    if "exp_name" in spikes_df.columns and spikes_df["exp_name"].nunique() > 1:
        raise ValueError(f"spike table mixes experiments: {sorted(spikes_df['exp_name'].unique())}")
    if not (isinstance(n_run, (int, np.integer)) and n_run > 0):
        raise ValueError(f"n_run must be a positive integer, got {n_run!r}")
    if not t_run_s > 0:
        raise ValueError(f"t_run_s must be > 0, got {t_run_s!r}")
    if len(spikes_df):
        trials = spikes_df["trial"].to_numpy()
        if trials.min() < 0 or trials.max() >= n_run:
            raise ValueError(f"trial numbers span {trials.min()}..{trials.max()}, "
                             f"outside 0..{n_run - 1}")
        t = spikes_df["t"].to_numpy()
        if t.min() < 0 or t.max() > t_run_s:
            raise ValueError(f"spike times span {t.min()}..{t.max()} s, outside 0..{t_run_s} s "
                             "(units or duration wrong?)")


def _as_id(flywire_id):
    if isinstance(flywire_id, (float, np.floating)):
        raise TypeError("flywire_id must be int64, not float")
    return np.int64(flywire_id)


def per_trial_rate(spikes_df, flywire_id, n_run, t_run_s):
    """Firing rate (Hz) of one neuron in each trial: array of length n_run, zero-filled."""
    _check_table(spikes_df, n_run, t_run_s)
    fid = _as_id(flywire_id)
    trials = spikes_df.loc[spikes_df["flywire_id"].to_numpy() == fid, "trial"].to_numpy()
    counts = np.bincount(trials, minlength=n_run).astype(np.float64)
    assert counts.shape == (n_run,)
    return counts / t_run_s


def per_trial_rates(spikes_df, flywire_ids, n_run, t_run_s):
    """Rates for several neurons: array of shape (len(flywire_ids), n_run), zero-filled."""
    return np.vstack([per_trial_rate(spikes_df, f, n_run, t_run_s) for f in flywire_ids])


def summary(rates):
    """Mean, population SD (ddof=0, as in Shiu's utils.get_rate) and n over trials."""
    r = np.asarray(rates, dtype=np.float64)
    if r.ndim != 1 or len(r) == 0 or np.isnan(r).any():
        raise ValueError("summary() needs a non-empty 1-D array of per-trial rates without NaN")
    return {"mean": float(r.mean()), "sd": float(r.std(ddof=0)), "sd_ddof": 0, "n": int(len(r))}
