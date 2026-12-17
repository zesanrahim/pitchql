# Holdout results (P33-P40)

Run on 2026-12-17 following `docs/holdout_protocol.md`, with `scripts/run_holdout.py`. Both teams as US.

## Expressed: 7 of 8

Expressed (D-064): P33, P35, P36, P37, P38, P39, P40. This assumes the team reads these eight queries next to their sentences, as agreed.

Not expressed: P34. As written, a loss with no opponent pass in the window counts as sustained pressure, so the query does not match its sentence, and no edit is made after a run. This is a query-writing error, not a limit of the language.

Judgement calls among the seven: P33 reads "sustained pressure" as at least two pressures; P36 leaves out the fourth way a transition ends (the switch to controlled possession).

## Matches found (true / unknown)

| pattern | StatsBomb (51 matches, Euro 2020) | Metrica Game 1 | IDSSE J03WMX |
|---|---|---|---|
| P33 successful counterpress | 62 / 0 | 0 / 0 | 0 / 0 |
| P34 sustained pressure | 2733 / 0 | 22 / 0 | 21 / 0 |
| P35 concession after a possession loss | 3068 / 0 | 73 / 1 | 43 / 17 |
| P36 offensive transition | 4867 / 0 | 156 / 0 | 95 / 0 |
| P37a controlled after two backward passes | 2114 / 0 | 36 / 0 | 0 / 89 |
| P37b controlled after two actions against a deep opposition | 985 / 4231 | 64 / 1 | 44 / 0 |
| P38 penalty-area entry | 3516 / 0 | 61 / 0 | 0 / 970 |
| P39 attackers against defenders | 1351 / 89290 | 119 / 19 | 93 / 0 (one team only) |
| P40 high turnover | 1593 / 0 | 44 / 0 | 28 / 0 |

## Why some are unknown or missing
- StatsBomb P37b and P39: 360 frames show only some players, so counts of players are ranges.
- IDSSE P37a and P38: the loader has no end location for passes and shots, so tests on it are unknown.
- IDSSE P39, one team: the interpreter crashed (`TypeError` in `set_of`, a player set with no value). Not fixed or rerun.

## Changes to the queries
Two syntax fixes, both before any result was seen: P34 (type error found by `check`) and P36 (passed `check` but could not run). No query was edited after its run. The first StatsBomb launches were stopped or lost before they wrote any result; the results above are from the one completed run per source.

## Found after the run (not fixed)
- P34: a loss with no opponent pass in the 6 s window satisfies "at least half" (0 of 0), so it is returned. The P34 counts include these.

## Limits
See `docs/holdout_protocol.md`. No labels exist, so there is no precision or recall. P39 and P37b were slow in the naive interpreter.
