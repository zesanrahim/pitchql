# Scoring against StatsBomb's labels

Seven corpus queries have a provider label (`provider_label` in `corpus/corpus_2.yaml`). The other 25 have none and cannot be scored this way (tracking queries: see the hand check).

Reproduce: `python3 scripts/score_labels.py --out dis.json`, then `python3 scripts/trace_disagreements.py dis.json` for the traced causes below (about 1 min more) (needs `data/statsbomb` with events and 360 files for the matches, see `docs/loader_statsbomb.md`; about 3 min for all 51 matches on 4 cores).

## Setup

- **Matches:** all 51 Euro 2020 matches in StatsBomb's open data (competition 55, season 43), every one with a 360 file. Both teams are `US` in each, so 102 runs per query. The first pass used 9 of them (the sample match and the 8 lowest ids, fixed before the first run); the numbers moved little on the full set (P02 recall 0.44 to 0.45, P03 recall 0.46 to 0.50, the rest within 0.06). Event-level examples below come from the 9-match pass unless a count says otherwise.
- **Independence:** the queries never read the labels. The scorer reads them from `Event.extra` after the query has run (D-020, independence rule). No query was changed to fit its label.
- **Unit:** the event the query returns (P02, P07, P19, P20), or the StatsBomb possession it starts in (P03, P06, P32, whose labels are play patterns of a possession). For P03 the unit is the possession of our first move after the turnover: when the turnover is an interception, StatsBomb files that event in the other team's possession (a first version of the scorer keyed on the turnover and wrongly counted 2 found counter-attacks as misses).
- **Unknown:** counted as a match in the "possible" columns and as no match in the "definite" columns (the true / unknown / false rule, 1.5).

## Results

| query | label | labelled | found (true + unknown) | precision definite | recall definite | precision possible | recall possible |
|---|---|---|---|---|---|---|---|
| P02 counterpress | `counterpress` | 5309 | 4248 + 0 | 0.56 | 0.45 | 0.56 | 0.45 |
| P07 switch of play | `pass.switch` | 1622 | 1606 + 0 | 1.00 | 0.99 | 1.00 | 0.99 |
| P19 through ball | `pass.technique = Through Ball` | 345 | 1293 + 14988 | 0.04 | 0.16 | 0.02 | 0.91 |
| P20 shot assist | `pass.shot_assist` | 833 | 857 + 0 | 0.97 | 1.00 | 0.97 | 1.00 |
| P03 counterattack | `play_pattern = From Counter` | 169 | 1115 + 0 | 0.08 | 0.50 | 0.08 | 0.50 |
| P06 possession from corner | `play_pattern = From Corner` | 461 | 461 + 0 | 1.00 | 1.00 | 1.00 | 1.00 |
| P32 possession from free kick | `play_pattern = From Free Kick` | 1348 | 1348 + 0 | 1.00 | 1.00 | 1.00 | 1.00 |

| query | TP (definite) | FP (definite) | FN (definite) | unknown & labelled | unknown & unlabelled | FN (even possible) |
|---|---|---|---|---|---|---|
| P02 | 2377 | 1871 | 2932 | 0 | 0 | 2932 |
| P07 | 1606 | 0 | 16 | 0 | 0 | 16 |
| P19 | 56 | 1237 | 289 | 259 | 14729 | 30 |
| P20 | 832 | 25 | 1 | 0 | 0 | 1 |
| P03 | 85 | 1030 | 84 | 0 | 0 | 84 |
| P06 | 461 | 0 | 0 | 0 | 0 | 0 |
| P32 | 1348 | 0 | 0 | 0 | 0 | 0 |

One tournament: read the ratios as a check on the queries, not as a measure of the language. P06 and P32 agree with the label by construction, because both just ask for a restart.

## Why they disagree

### P02 counterpress (5,309 labelled; 1,871 extra, 2,932 missed)

1. **One match per turnover (the known limit, rule 4.6).** The query returns only the first pressing action after each turnover; StatsBomb flags every one. To test this, I ran a variant outside the repo that makes the pressing action the only step and asks for a turnover in the 5 s before it (`NOT NOT EXISTS t : turnover(team = OPP) BETWEEN a.t - 5s AND a.t`, the idea in the P02 header). On all 51 matches recall goes from 0.45 to 0.77, precision stays at 0.54. So about 30 points of recall come from this one rule, and the query should be rewritten this way.
2. **Lost aerial duels count as pressing.** In the variant's output on all 51 matches, 1,053 false positives are `aerial_lost` duels; only 81 such duels carry the flag. A lost header contest is not pressing. The query should take tackles only, not every duel.
3. **Our turnover is broader than StatsBomb's.** With the original query on 3 matches (3795506, 3788741-42), 106 of 117 false positives follow a turnover where StatsBomb flagged nothing in the next 5 s. We count every change of possession; StatsBomb seems to flag only some losses (the rule is not in the open-data spec, so this is a guess). This cannot be fixed from events alone, and is a real difference between the two definitions.
4. **Passes carry the flag.** 240 of the 2,932 missed events are passes (the flag is on any event type); the query lists no pass in its pressing types. Whether a pass can be a counterpress is a definition question for the team.

### P03 counterattack (169 labelled; 1,030 extra, 84 missed)

- **The extras are a different definition, not a bug.** The query is geometric (direct, 15.75 m or more upfield, from outside the attacking third). StatsBomb's `From Counter` is the annotator's judgement of how the possession began. Of the 1,030 extras, 456 are labelled `Regular Play`, 210 `From Throw In`, 110 `From Free Kick`, 96 `From Keeper`, 81 `From Goal Kick`, 41 `From Corner`, 22 `From Kick Off`, 13 `Other` and 1 `From Counter`. Direct play after a turnover is common; only some of it is called a counter. So the query describes "a fast direct attack", not "StatsBomb's counter".
- **All 84 misses, traced** (`scripts/trace_disagreements.py`, full 51 matches). For each missed possession I took our moves inside StatsBomb's possession and re-ran the query with one test relaxed at a time. Four causes, no overlap:
  1. **Our possession is longer than StatsBomb's (46).** The moves inside StatsBomb's possession pass all three tests, but under `WITHIN POSSESSION` the list `m` runs to the end of *our* possession (4.6), which ends only when the other team takes the ball. StatsBomb also ends a possession at a stoppage or restart, so `m` carries on into the next StatsBomb possession and the direct start is diluted. This is a unit mismatch between the two possession definitions, and it also affects every `WITHIN POSSESSION` query scored by possession.
  2. **Below the threshold inside StatsBomb's own possession (25).** 23 have directness under 0.75 and 2 have a forward gain under 15.75 m. These are real disagreements on the thresholds.
  3. **The query's tests are applied differently from the label's possession (12).** In 8 the turnover event's own move is not counted (`m` comes after `t`), so directness or distance falls short (relaxing the distance test recovers 4, the directness test 4). In 3 the turnover is in our attacking third, which the query excludes. In 1 no single test is the cause (3788776 #141, found only with all three relaxed).
  4. **No turnover by our rule (1).** Our possession model already had us holding the ball (1.8), so there is no change of holder.


### P19 through ball (345 labelled; 1,293 + 14,988 found)

- **Definite answers are mostly wrong.** Only 56 of 1,293 are labelled. The query asks for a pass that starts behind their last line and ends beyond it. That includes any long ball: of the 1,237 false positives, 760 are high passes, 585 are 30 m or longer, and 653 failed. The label is an annotator's call that a pass splits the defence, and it is mostly ground or low passes into space.
- **Unknown is the common answer (14,988).** The deepest defender is often outside the visible area, so the last line is a range. Recall counting unknown is 0.91: of the 345 labelled passes, 259 are unknown and 56 true. This is the 360 limit working as designed (1.5), not an error. It does mean the definite answers are of little use on 360 data.
- **Missed (30 even counting unknown), all traced:** every one starts behind their last line and none ends beyond it (tested by relaxing one half of the query at a time). 27 are failed passes and 29 are 23 m or shorter. The annotator calls these through balls although the pass stops short of the line. The query asks for a crossing of the line, so these are a definition difference, not an error.

### P20 shot assist (833 labelled; 832 found, 25 extra, 1 missed)

All 25 extras, traced on the full 51 matches (the shot is the one our query paired with the pass): **StatsBomb links no assist to any of those 25 shots** (no `key_pass_id` at all), so they are passes before a shot that the label does not call an assist. Four shapes:
- **11: the receiver is fouled and the free kick is taken as a shot 48 to 178 s later.** In our model the team still holds the ball, so it is one possession; StatsBomb starts a new one at the free kick (the same unit mismatch as P03). Includes #2075 (match 3795506) in `docs/interpreter.md`.
- **10: a duel, block, dribbled-past or miscontrol event comes between the pass and a shot 1 to 10 s later** (for example #2638 in match 3795506 and 3788741 #904).
- **2: the receiver wins a foul and shoots within 10 s** (#1271 in match 3795506 and 3788743 #1888).
- **2: a carry or dribble, then the shot within 10 s.**
(An earlier version of this note said `key_pass_id` differs; it is absent on all 25.) Requiring the shot to follow within a few seconds, or the ball to stay with the receiver, would remove all 25. The query was not changed. The 1 miss (3788766 #1150) is a labelled assist that is a *failed* pass; the query asks for a successful one.

### P07 switch of play (1,622 labelled; 16 missed)

All 16 misses, on the full 51 matches, cross exactly 34.0 m of width. That is exactly 40 StatsBomb units, half of the 80-unit pitch. The StatsBomb specification says two things: "more than 40 yards of the width" (the sentence in our corpus) and "at least 50% of the pitch vertically" (the attribute's description in the Pass table). The label counts a tie, our sentence does not. The query follows its source sentence (`>`). This is a team decision, not an error: keep `>` and report the 16 as boundary cases, or switch to `>=` and cite the second sentence. Not changed.

## What to do with it

- Rewrite P02 as one match per pressing action (finding 1); list tackles only (finding 2). Re-score.
- Decide on passes and on StatsBomb's narrower turnover for P02 (findings 3 and 4).
- P19: keep the definition, but write in the report that on 360 data it is mostly unknown, and that it is far wider than the human label.
- P03: report that it measures a fast direct attack. Do not claim it reproduces `From Counter`. Decide whether `m` should stop at a stoppage (finding 2) and whether the turnover's own move counts towards the distance (finding 3).
- P20 and P07: not changed. P20: the 25 extras are all a pass before a shot that StatsBomb does not call an assist; P07: the 16 misses are a tie at the boundary. Both are team decisions (above).
- Not changed anywhere: no query was edited to fit its label (independence rule). Every decision above changes what a query means, so it goes to the team.
- Not done: other tournaments (only Euro 2020 was scored). Every disagreement in the table is now traced, except P02's 2,932 misses and 1,871 extras, which are explained by cause (findings 1 to 4) with counts for some but not traced one by one.
