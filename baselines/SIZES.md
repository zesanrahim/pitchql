# Baseline sizes (lines of code / tokens, comments and blank lines excluded)

PitchQL query plus, for each baseline, the code needed to say the same pattern. The baselines also need columns computed before they run (possession ids, turnover flags, per-frame geometry); that work is NOT counted here.

| pattern | PitchQL | pandas | MATCH_RECOGNIZE | FlinkCEP |
|---|---|---|---|---|
| P01 | 10 / 140 | 29 / 508 | 17 / 206 | 19 / 430 |
| P03 | 8 / 107 | 20 / 343 | 15 / 164 | 8 / 174 |
| P05 | 17 / 242 | 53 / 729 | 14 / 114 | 6 / 117 |
| P09 | 14 / 323 | 18 / 250 | 13 / 124 | 8 / 237 |
| P13 | 8 / 103 | 22 / 359 | 15 / 132 | 8 / 186 |
| P27 | 5 / 83 | 24 / 349 | 16 / 135 | 2 / 59 |

The pandas versions have been run on toy data. P01's pandas version has also been run on 6 StatsBomb matches (12 runs) by `run_p01.py`: it agrees with PitchQL (0 press-traps each). With the press step removed, pandas finds 2 and PitchQL 1. The 2 are a tackle and a loose-ball recovery 1 s apart in one move (match 3795506, #2125 and #2126); PitchQL keeps one by D-033 (one match per start event). P01's SQL version has been run in Trino (TRINO.md). The other SQL versions and all FlinkCEP versions are written by hand and unrun. Tokens are words and symbols split by a simple rule, so treat them as a rough measure.

**Read the small numbers with care.** Where a baseline is shorter than PitchQL (P05, P09 and P27 in SQL or FlinkCEP), it is because the baseline file skips the hard part: the geometry or clustering is done by code that is not counted (P27's FlinkCEP is 2 lines because the clustering is only named as a helper, not written). The fair comparison is the whole job, not the pattern text.
