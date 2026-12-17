# Scoring against StatsBomb's labels

Seven corpus queries have a provider label (`provider_label` in `corpus/corpus_2.yaml`). The other 25 have none and cannot be scored this way (tracking queries: see the hand check).

Reproduce: `python3 scripts/score_labels.py` (needs `data/statsbomb` with the 9 matches below, see `docs/loader_statsbomb.md`; about 30 s).

## Setup

- **Matches:** Euro 2020 sample match 3795506 plus the eight matches with the lowest ids (3788741-3788748). Fixed before the first run, not tuned. Both teams are `US` in each, so 18 runs per query.
- **Independence:** the queries never read the labels. The scorer reads them from `Event.extra` after the query has run (D-020, independence rule). No query was changed to fit its label.
- **Unit:** the event the query returns (P02, P07, P19, P20), or the StatsBomb possession it starts in (P03, P06, P32, whose labels are play patterns of a possession).
- **Unknown:** counted as a match in the "possible" columns and as no match in the "definite" columns (the true / unknown / false rule, 1.5).

## Results

| query | label | labelled | found (true + unknown) | precision definite | recall definite | precision possible | recall possible |
|---|---|---|---|---|---|---|---|
| P02 counterpress | `counterpress` | 951 | 769 + 0 | 0.54 | 0.44 | 0.54 | 0.44 |
| P07 switch of play | `pass.switch` | 263 | 261 + 0 | 1.00 | 0.99 | 1.00 | 0.99 |
| P19 through ball | `pass.technique = Through Ball` | 58 | 176 + 2611 | 0.03 | 0.10 | 0.02 | 0.95 |
| P20 shot assist | `pass.shot_assist` | 129 | 134 + 0 | 0.96 | 1.00 | 0.96 | 1.00 |
| P03 counterattack | `play_pattern = From Counter` | 28 | 203 + 0 | 0.05 | 0.39 | 0.05 | 0.39 |
| P06 possession from corner | `play_pattern = From Corner` | 73 | 73 + 0 | 1.00 | 1.00 | 1.00 | 1.00 |
| P32 possession from free kick | `play_pattern = From Free Kick` | 216 | 216 + 0 | 1.00 | 1.00 | 1.00 | 1.00 |

| query | TP (definite) | FP (definite) | FN (definite) | unknown & labelled | unknown & unlabelled | FN (even possible) |
|---|---|---|---|---|---|---|
| P02 | 414 | 355 | 537 | 0 | 0 | 537 |
| P07 | 261 | 0 | 2 | 0 | 0 | 2 |
| P19 | 6 | 170 | 52 | 49 | 2562 | 3 |
| P20 | 129 | 5 | 0 | 0 | 0 | 0 |
| P03 | 11 | 192 | 17 | 0 | 0 | 17 |
| P06 | 73 | 0 | 0 | 0 | 0 | 0 |
| P32 | 216 | 0 | 0 | 0 | 0 | 0 |

Nine matches, one tournament: read the ratios as a check on the queries, not as a measure of the language. P06 and P32 agree with the label by construction, because both just ask for a restart.

## Why they disagree

### P02 counterpress (951 labelled; 355 extra, 537 missed)

1. **One match per turnover (the known limit, rule 4.6).** The query returns only the first pressing action after each turnover; StatsBomb flags every one. To test this, I ran a variant outside the repo that makes the pressing action the only step and asks for a turnover in the 5 s before it (`NOT NOT EXISTS t : turnover(team = OPP) BETWEEN a.t - 5s AND a.t`, the idea in the P02 header). Recall goes from 0.44 to 0.74, precision stays at 0.51. So about 30 points of recall come from this one rule, and the query should be rewritten this way.
2. **Lost aerial duels count as pressing.** In the variant's output on 4 matches (3795506, 3788741-43), 96 false positives are `aerial_lost` duels; only 8 such duels carry the flag. A lost header contest is not pressing. The query should take tackles only, not every duel.
3. **Our turnover is broader than StatsBomb's.** With the original query on 3 matches (3795506, 3788741-42), 106 of 117 false positives follow a turnover where StatsBomb flagged nothing in the next 5 s. We count every change of possession; StatsBomb seems to flag only some losses (the rule is not in the open-data spec, so this is a guess). This cannot be fixed from events alone, and is a real difference between the two definitions.
4. **Passes carry the flag.** 53 of the missed events are passes (the flag is on any event type); the query lists no pass in its pressing types. Whether a pass can be a counterpress is a definition question for the team.

### P03 counterattack (28 labelled; 192 extra, 17 missed)

- **The extras are a different definition, not a bug.** The query is geometric (direct, 15.75 m or more upfield, from outside the attacking third). StatsBomb's `From Counter` is a judgement by the annotator about how the possession began. Of the 192 extras, 101 are labelled `Regular Play`, 38 `From Throw In`, 16 `From Free Kick`, 11 `From Goal Kick`, 10 `From Keeper`, 7 `From Corner`, 5 `From Kick Off`, 4 `Other`. Direct play after a turnover is common; only some of it is called a counter. Precision stays low whatever the threshold, so the query describes "a fast direct attack", not "StatsBomb's counter".
- **Missed (17):** 3 start with no turnover by our definition (a possession that begins without one). Of the other 14, 4 have a possession shorter or less direct than the thresholds (directness 0.51 to 0.70). The remaining 10 pass the thresholds when I add up the whole possession, so something else in the pattern rejects them; **not diagnosed yet**. Worth a look by the person who owns the query.

### P19 through ball (58 labelled; 176 + 2611 found)

- **Definite answers are mostly wrong.** Only 6 of 176 are labelled. The query asks for a pass that starts behind their last line and ends beyond it. That includes any long ball: 105 of the 170 false positives are high passes, 83 are 30 m or longer, and 101 failed. The label is an annotator's call that a pass splits the defence, and it is mostly ground or low passes into space.
- **Unknown is the common answer (2,611).** The deepest defender is often outside the visible area, so the last line is a range. Recall counting unknown is 0.95: of the 58 labelled passes, 49 are unknown and 6 true. This is the 360 limit working as designed (1.5), not an error. It does mean the definite answers are of little use on 360 data.
- **Missed (3, all failed passes):** short passes (2 to 6 m) that the query has as false. Not examined further.

### P20 shot assist (129 labelled; all found, 5 extra)

All 5 extras have the same shape: the receiver keeps the ball (or loses and wins it back), dribbles, and shoots 7 to 10 s later, so the pass is not the one StatsBomb links to the shot (`key_pass_id` differs). Three are in `docs/interpreter.md` (#1271, #2075, #2638). The other two are 3788741 #904 and 3788743 #1888. Requiring the shot to follow within a few seconds, or the ball to stay with the receiver, would remove them. The query was not changed.

### P07 switch of play (263 labelled; 2 missed)

Both misses (3788748 #1232 and #3242) cross exactly 34.0 m of width; the query says "more than 34 m", the label seems to use 34 m or more (not confirmed). A tie at the boundary: change `>` to `>=` if the corpus sentence allows it (check the source wording first).

## What to do with it

- Rewrite P02 as one match per pressing action (finding 1); list tackles only (finding 2). Re-score.
- Decide on passes and on StatsBomb's narrower turnover for P02 (findings 3 and 4).
- P19: keep the definition, but write in the report that on 360 data it is mostly unknown, and that it is far wider than the human label.
- P03: report that it measures a fast direct attack. Do not claim it reproduces `From Counter`.
- P20 and P07: small query edits above, if the team agrees.
- Not done: the 10 undiagnosed P03 misses, and a larger sample (the other 42 Euro 2020 matches are available).
