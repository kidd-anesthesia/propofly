"""Known facts about the reference data, stated BEFORE looking (CLAUDE.md "Known facts" and
prompts/01_scaffold_and_baseline.md, Phase 2). Tests and scripts assert against these.

Never edit a number here to make a check pass. A mismatch is a finding to report.
"""
V630 = {
    "n_neurons": 127_400,
    "n_edges": 14_687_178,
    "n_negative": 5_886_646,
    "n_positive": 8_800_532,
    "n_zero": 0,
    "sum_positive": 31_462_331,
    "sum_negative": -21_331_308,
}

MN9 = 720575940660219265
SUGAR_ID_ABSENT_IN_V783 = 720575940620900446

# Shiu's shipped reference outputs (external/Drosophila_brain_model/results/example/), v630,
# 30 trials x 1 s. Stated in CLAUDE.md / prompt 01 Phase 3 before our readout was written.
# MN9: mean ± population SD (ddof=0), to 0.1 Hz. Sugar GRN: mean over the 21 neurons, given
# only to ~1 Hz ("≈ 99", "≈ 197").
GOLDEN = {
    "sugarR_100Hz.parquet": {"commanded_hz": 100, "mn9_mean": 67.0, "mn9_sd": 6.6, "sugar_mean_approx": 99},
    "sugarR.parquet": {"commanded_hz": 200, "mn9_mean": 93.3, "mn9_sd": 3.2, "sugar_mean_approx": 197},
}
GOLDEN_N_RUN = 30
GOLDEN_T_RUN_S = 1.0
SHIU_DEFAULT_R_POI_HZ = 150

# Gate 1 criteria (prompts/01 Phase 4 step 4; stimulus criterion changed 2026-12-07 before any
# Phase 4 data existed, see docs/decisions.md). Applied by src/propofly/gate.py.
GATE1 = {
    "welch_se_multiplier": 3,       # pass if |ours - reference| < 3 x Welch SE of the difference
    "welch_ddof": 1,                # sample variance in the SE
    "welch_applies_to": ["mn9_per_trial_rate", "sugar_grn_per_trial_mean_rate"],
    "commanded_deficit": "reported for information only (not a criterion)",
    "mn9_trial_sd_must_exceed": 0.0,
    "submodule_must_be_clean": True,
}
