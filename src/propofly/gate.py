"""Gate 1 statistics (prompts/01 Phase 4 step 4; criteria in expected.GATE1)."""
import numpy as np

from . import expected


def welch_compare(ours, reference, k=None):
    """Welch comparison of two sets of per-trial values.

    Pass if |mean(ours) - mean(reference)| < k * SE, SE = sqrt(s1^2/n1 + s2^2/n2) with ddof=1.
    """
    k = expected.GATE1["welch_se_multiplier"] if k is None else k
    a = np.asarray(ours, dtype=np.float64)
    b = np.asarray(reference, dtype=np.float64)
    for name, x in (("ours", a), ("reference", b)):
        if x.ndim != 1 or len(x) < 2 or np.isnan(x).any():
            raise ValueError(f"{name}: need a 1-D array of >= 2 per-trial values without NaN")
    ddof = expected.GATE1["welch_ddof"]
    va, vb = a.var(ddof=ddof) / len(a), b.var(ddof=ddof) / len(b)
    se = float(np.sqrt(va + vb))
    if se == 0:
        raise ValueError("SE of the difference is 0 (identical trials in both sets?); "
                         "the test is undefined")
    diff = float(a.mean() - b.mean())
    df = (va + vb) ** 2 / (va ** 2 / (len(a) - 1) + vb ** 2 / (len(b) - 1)) if va + vb else float("nan")
    return {"ours_mean": float(a.mean()), "ref_mean": float(b.mean()), "diff": diff, "se": se,
            "z": diff / se, "welch_df": float(df), "k": k, "pass": abs(diff) < k * se,
            "n_ours": int(len(a)), "n_ref": int(len(b))}


def commanded_deficit(per_trial_means, commanded_hz):
    """Information only: how far the mean GRN rate falls below the commanded rate."""
    m = float(np.mean(per_trial_means))
    return {"mean_hz": m, "commanded_hz": commanded_hz, "deficit_hz": commanded_hz - m,
            "deficit_pct": 100 * (commanded_hz - m) / commanded_hz}
