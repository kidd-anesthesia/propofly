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
