# Hand check of the tracking results

Tracking answers have no provider label, so they cannot be scored (`docs/scoring.md`). This is the check instead (`docs/interpreter.md`, tracking table).

Reproduce: `python3 scripts/handcheck_tracking.py metrica` and `python3 scripts/handcheck_tracking.py idsse` (needs `data/metrica` and `data/idsse`, see `docs/loader_tracking.md`; several minutes each, mostly the interpreter run).

## Method

- **Independent code.** The script reads the raw CSV / XML itself and applies the conditions of each query as written in `queries/*.pql`, frame by frame. It shares no code with the interpreter, and takes only its printed list of answers. Speed is computed from positions over 5 frames (D-025). IDSSE's own speed column is not used.
- **What it proves.** For every printed answer: the state holds on every frame inside the printed interval. A margin of 2 frames at each edge is left out, because printed times have 0.1 s resolution (2.5 frames). It checks the implementation against the written rule; it does not test whether the rule is a good definition of the football idea.
- **What it can't decide.** "The other team has the ball" comes from events and possession (1.8), which a script can't judge. For Metrica P22 I read all 18 answers against the raw event file by hand (below). For IDSSE I did not.

## Results

| query | source | answers | geometry / speed correct | possession read by hand |
|---|---|---|---|---|
| P14 run in behind | Metrica (home / away) | 4 / 5 | 9 of 9 | not read (needs the carrier rule, below) |
| P14 run in behind | IDSSE (Köln / Bayern) | 1 / 3 | 4 of 4 | not read |
| P22 horizontal compactness | Metrica | 11 / 7 | 18 of 18 | 18 of 18 consistent |
| P22 horizontal compactness | IDSSE | 4 / 7 | 11 of 11 | not read |
| P25 movement to receive | Metrica | 7 / 5 | 12 of 12 (the `moving` state only) | not read |

No answer was wrong on its geometry or speed. For P14 the check also confirms that the runner starts level with or behind their last line, ends beyond it inside `b`, and is never within 2 m of the ball.

## Metrica P22: possession read against the raw events

In all 18, the interval edges sit on events: `w` or `n` starts at the other team's recovery or pass, and ends at our recovery, or at a restart. Four things are worth the team's attention:

1. **Five answers lean on a stoppage.** Under 1.8 a possession lasts until the other team's next controlling event, so a dead ball still counts as the other team having it. If dead balls were excluded, these would change:
   - home P1 05:25.9: `w` is 13.4 s with no event, ending at our goal kick.
   - home P1 13:21.0: `w` is 4.6 s with no event, ending at our throw-in.
   - home P2 04:42.0: `w` is entirely inside a foul stoppage (event at 282.0 s, free kick at 293.0 s), and `n` starts in it.
   - home P2 17:37.4: `w` is in the stoppage before our goal kick, and 3.0 s of `n`'s 5.2 s follow a foul.
   - away P2 32:44.1: our keeper holds the ball for 53 s; `n` is mostly that.
   Whether a stoppage should count is a definition question (it affects P22 and every `has_ball`). Worth a line in `docs/semantics.md` 1.8.
2. **A loose ball stays with its last team.** For example at 10:12 the other team loses the ball (620.8 s) and our interception comes at 625.8 s; the interval runs to 625.9. This follows 1.8 and is consistent, but it is a choice.
3. **The possession filter does most of the work.** Geometry alone (wide for 1 s, then narrow for 3 s within 10 s) gives 37 / 31 candidates on Metrica and 33 / 44 on IDSSE. The interpreter returns 11 / 7 and 4 / 7. The filtered-out candidates were not checked, so I can't say the filter is right in the other direction (completeness).
4. **Edge times are not checked.** Only the inside of each interval is tested (2-frame margin), so an interval that ends a frame or two too early or late would not be caught. On Metrica P22 the edges sit on event times to within 0.1 s, which I read by hand.

## Not checked

- **P05, P15, P18, P21, P26, P28, P29, P30**, the other tracking queries (`docs/interpreter.md` lists them). Their counts are small, so they are a short job each; P21 takes 87 s a team.
- **P25 beyond `moving`:** `first_line` clusters the opponent into lines (`lowest_line`, 5 m gap), and the receipt is derived from a pass. Both need a hand reading of the rule.
- **P14's carrier rule** ("nearest player of the team in possession within 2 m", D-038). I check the runner is never within 2 m of the ball, which is stronger than needed, so it can't pass wrongly, but it would reject a correct answer where the runner is the carrier for a moment.
- **IDSSE possession** and event times (IDSSE events are late and noisy, 1.7; a fitted `event_time_offset` is still pending).
- **Completeness** of any query: only answers the interpreter printed were checked.
