# Baseline coverage for the 26 patterns not written out (on paper)

Answers reviewer question 5 for P02, P04, P06, P07, P08, P10, P11, P12, P14-P26, P28-P32 (D-066). **This is our judgement from reading each pattern, not tested code.** The six written in full (P01, P03, P05, P09, P13, P27) are in this folder.

**How to read it.** Pandas is ordinary Python, so it can say anything with enough code. The question for pandas is only what it loses. MATCH_RECOGNIZE (MR) and FlinkCEP are pattern languages, so for them the question is what the pattern text can say.

- **Y**: the pattern text says it from a flat table of events (or frames), with no extra columns.
- **P**: only with columns computed before the pattern runs, or a filter afterwards (the work is outside the pattern).
- **N**: cannot be said without changing what the pattern means.

**What decides it (codes):**
- **U**: no "unknown" when players are off camera. Baselines see only listed players, so the answer is true or false. Hits every pattern that counts players in a 360 frame.
- **Pos**: possession must be a precomputed column (id, start, end, holder).
- **Geo**: per-frame geometry (last line, unit lines, counts near a point) must be precomputed.
- **Neg**: "no event in a window" before and after an event. MR cannot look back from a match; FlinkCEP's `notFollowedBy` looks forward only and cannot end a pattern.
- **St**: states with a minimum length and gaps bridged, or two states compared (overlap, one after the other). MR can count frames in a row, but cannot bridge gaps or compare intervals; the rest is done in a join afterwards.
- **Dist**: "three different players" (distinct counts) is not a pattern construct.
- **Tie**: the clock-only window rule for tied timestamps (1.7) is not modelled; arrival or sort order decides.

| Pattern | pandas | MR | FlinkCEP | What decides it |
|---|---|---|---|---|
| P02 counterpress | Y (code) | P | P | Pos: turnover is precomputed; then a 5 s window |
| P04 double switch | Y (code) | P | P | Pos (same possession); run of passes, twice, once per side |
| P06 possession from corner | Y (code) | P | P | Pos: the end of the possession |
| P07 switch of play | Y | Y | Y | one event, one comparison |
| P08 rest defence | Y, loses unknown | P | P | U, Geo: players behind the ball per event; Pos |
| P10 build-up attack | Y (code) | P | P | Pos (partition by possession); `{10,}` passes then a finish |
| P11 pressed sequence | Y (code) | P | P | Pos: first and last event of the possession; count of passes |
| P12 cross | Y | Y | Y | one event, geometry on its own coordinates |
| P14 run in behind | Y (code) | P | P | St: run state, beyond-line state and their overlap; Geo; Pos |
| P15 run ahead of ball | Y (code) | P | P | St, Geo, Pos |
| P16 goal-kick press | Y, loses unknown | P | P | U, Geo (count in a zone); three alternative branches |
| P17 underloaded press | Y, loses unknown | N | N | Neg (no other pressure within 2 s either side); U |
| P18 third man run | Y (code) | P | P | St (run state inside a 6 s sequence); Geo (nobody within 3 m) |
| P19 through ball | Y, loses unknown | P | P | Geo: last line per event; U |
| P20 shot assist | Y (code) | P | P | one definition of "controlling" needed inside the pattern; Pos |
| P21 drop when leading late | Y (code) | P | P | St (30 s states, 15 s bridge, two in sequence); score and clock columns |
| P22 horizontal compactness | Y (code) | P | P | St (two states in sequence); Geo (width per frame) |
| P23 collective counterpress | Y, loses unknown | P | P | Dist (3 different pressers); Pos |
| P24 passing through the press | Y, loses unknown | P | P | Geo (counts at two instants); `next` event; U |
| P25 movement in front of line | Y (code) | P | P | St, Geo (unit lines); position at a time |
| P26 in-to-out movement | Y (code) | P | P | St, Geo (unit lines, team shape) |
| P28 come and go | Y (code) | P | P | St (two states one after the other, no gap) |
| P29 pushing the line | Y (code) | P | P | St, Geo (lines before and after), U-free on tracking |
| P30 offside to onside | Y (code) | P | P | St, Geo (second-last defender at two instants) |
| P31 pushing on | Y (code) | Y | P | pass, pressure, receipt within 8 s; distance test on a column |
| P32 possession from free kick | Y (code) | P | P | Pos: the end of the possession |

## What this says
- **A pattern language is enough for 3 patterns** (P07, P12, and P31 in MR): single events with a comparison, or a short plain sequence.
- **Nothing is flatly inexpressible in pandas**, because it is general code. What it loses is the unknown (U) and the clock-only window rule (Tie).
- **Two patterns cannot be said in MR or FlinkCEP at all without changing them:** P17 (looking back and forward from one event) and, in practice, anything that compares two states. The rest need the hard part done outside the pattern.
- **The pattern in every "P" row:** possession, geometry, and states come in as precomputed columns. PitchQL says them inside the query. That is the comparison the evaluation is about.
- **Not checked:** none of this was run. A reviewer, or Bashir, should check the P and N calls against the written baselines before the writeup uses them.
