# Competing published definitions: "cross"

Zesan's Dec 15-16 task in `docs/schedule.md`. Three providers publish a definition of a cross. Each is written as a PitchQL query and run on the same StatsBomb matches. The results are compared with each other and with StatsBomb's own human-tagged `cross` flag.

The point for the paper: a word that analysts use as if it had one meaning gives three different sets of passes. PitchQL makes the author write every choice down as a line of the query, so the difference is visible and can be measured.

Run: `python3 scripts/compare_cross.py` (needs the 8 matches in `data/statsbomb`, see `docs/loader_statsbomb.md`; about 5 s).

## The three definitions

| provider | source, verbatim | query |
|---|---|---|
| **Opta** | "A ball played from a wide position that targets a teammate(s) in a central area in close proximity to the goal. The delivery must have an element of lateral movement from a wider position to a more central area in front of goal." (Opta Analyst definitions page, in `corpus/corpus_2.yaml` as P12) | `queries/P12.pql` |
| **StatsBomb** | "A pass is marked as a cross if it originates from any of the following attacking zones (on either side of the pitch): … And intersects the following zone" (Open Data Specification v1.1, Appendix 6, p. 39). The zones are drawn, not given in numbers. | `queries/definitions/cross_statsbomb.pql` |
| **Wyscout** | "A ball played from the offensive flanks aimed towards a teammate in the area in front of the opponent's goal." "Includes just open play crosses, not set play crosses (corners/free kicks)." The flanks are the outer 23 m of a 68 m width. (https://dataglossary.wyscout.com/cross/, retrieved 2026-12-15) | `queries/definitions/cross_wyscout.pql` |

What each author had to decide, because the source doesn't say:

| question | Opta (P12) | StatsBomb spec | Wyscout |
|---|---|---|---|
| where it starts | wide (`|y| >= 20.16 m`), in their half | three drawn zones: wide of the box up to 45 yards out, plus a triangle at the corner of the box | flank (`|y| >= 11 m`), attacking third (our choice) |
| where it goes | central, at box depth | a box-deep strip from the near box edge to the far touchline | the penalty box (our choice; the page names no zone) |
| sideways movement | at least 5 m inward (our number) | implied by the zones | not required |
| set pieces | corners excluded | nothing excluded | open play only |
| how a number was found | our placeholders | read off a drawing (about 1 yard of error) | the page's 23 m flanks |

The table in each query header lists every one of these choices (D-064).

## Results (8 Euro 2020 matches, both teams as `US`: 8,295 passes, 186 tagged as crosses by StatsBomb)

| definition | passes it calls a cross | also tagged by StatsBomb | share of the tagged crosses it finds | share of its crosses that are tagged |
|---|---|---|---|---|
| Opta (P12) | 139 | 108 | 58% | 78% |
| StatsBomb spec | 339 | 183 | 98% | 54% |
| Wyscout | 328 | 153 | 82% | 47% |

| pair | in both | only in first | only in second | Jaccard |
|---|---|---|---|---|
| Opta / StatsBomb spec | 132 | 7 | 207 | 0.38 |
| Opta / Wyscout | 112 | 27 | 216 | 0.32 |
| StatsBomb spec / Wyscout | 230 | 109 | 98 | 0.53 |

**All three agree on 112 passes. At least one calls 444 passes a cross, so 332 (75%) are disputed.**

## Why they differ

1. **Opta is the narrowest.** It is the only one that requires sideways movement (at least 5 m toward the middle), and its target is the central area only. A ball from the flank to the far post with little inward movement is a cross to StatsBomb and Wyscout, but not to Opta.
2. **StatsBomb's published zones catch nearly everything StatsBomb tags (98%), but StatsBomb tags only about half of what its zones catch (54%).** Looking at the 156 passes the zones catch but the tag doesn't:

   | pass height, restart | in the zones | not tagged |
   |---|---|---|
   | high, open play | 137 | 22 |
   | ground, open play | 67 | 40 |
   | high, corner | 64 | **64** |
   | low, open play | 45 | 21 |
   | high, free kick | 14 | 1 |
   | throw-ins | 10 | 8 |

   No corner is tagged as a cross, and most ground passes aren't either. The appendix says neither. So the human tag is not the published definition: it adds an unwritten "not a corner" rule, and in practice "not along the ground" too.
3. **Wyscout's flank is wider** (`|y| >= 11 m` against about 18.7-20 m), so it takes passes from the half-spaces that the other two call ordinary passes into the box. It also drops every set piece.

## What this shows about the language

- **Every choice is one line.** In each pair, the disagreement can be traced to a specific `WHERE` line: the inward-movement line, the restart line, the flank width. A dataset flag can't be argued with in this way. A query can.
- **Scoring against a provider's label measures the labeller's habits, not their definition.** The best score against the StatsBomb tag would come from adding "not a corner, not a ground pass" to the StatsBomb query. That would fit the label, and it is exactly what the independence rule forbids. We report the published definition as written.
- **One gap in the language:** StatsBomb's "intersects the zone" is about the ball's path, and 3.2 can only test where a pass ends. The query reads it as "ends in", which misses passes that cross the zone and end beyond it. A segment-crosses-area test would close the gap. It belongs in the future-work list, since the semantics are frozen.
- **A drawn definition has to be turned into numbers by someone.** The StatsBomb query records how each number was read off the drawing. Two people reading the same picture could disagree by about a yard.

## Not done

- Only "cross" is compared. "Counterpress" (StatsBomb: "pressing actions within 5 seconds of an open play turnover") is already written as P02, but no second published definition is in the corpus to compare it with.
- The disputed passes are counted, not watched. A sample should be looked at in video or in the viewer before the paper says which definition is "right". The paper's claim is only that they differ, and by how much.
