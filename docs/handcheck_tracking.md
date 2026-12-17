# Hand check of the tracking results

Tracking answers have no provider label, so they cannot be scored (`docs/scoring.md`). This is the check instead (`docs/interpreter.md`, tracking table).

Reproduce: `python3 scripts/handcheck_tracking.py metrica` and `python3 scripts/handcheck_tracking.py idsse`; for IDSSE possession add `--possession` (`... idsse data/idsse --possession`), and `... idsse data/idsse --strip PERIOD FROM TO home|away` prints the IDSSE events in a window (needs `data/metrica` and `data/idsse`, see `docs/loader_tracking.md`; several minutes each, mostly the interpreter run).

## Method

- **Independent code.** The script reads the raw CSV / XML itself and applies the conditions of each query as written in `queries/*.pql`, frame by frame. It shares no code with the interpreter, and takes only its printed list of answers. Speed is computed from positions over 5 frames (D-025). IDSSE's own speed column is not used.
- **What it proves.** For every printed answer: the state holds on every frame inside the printed interval. A margin of 2 frames at each edge is left out, because printed times have 0.1 s resolution (2.5 frames). It checks the implementation against the written rule; it does not test whether the rule is a good definition of the football idea.
- **What it can't decide.** "The other team has the ball" comes from events and possession (1.8), which a script can't judge. For Metrica P22 I read all 18 answers against the raw event file by hand (below). For IDSSE I compared all 15 answers with the provider's own possession and ball-alive flags (`BallPossession`, `BallStatus`) and read the 5 that disagree against the events (below). The provider's flags are labels: used here to check, never read by the language (independence rule).

## Results

| query | source | answers | geometry / speed correct | possession read by hand |
|---|---|---|---|---|
| P14 run in behind | Metrica (home / away) | 4 / 5 | 9 of 9 | not read (needs the carrier rule, below) |
| P14 run in behind | IDSSE (Köln / Bayern) | 1 / 3 | 4 of 4 | 4 of 4 agree with the provider (US has the ball 100% of the run) |
| P22 horizontal compactness | Metrica | 11 / 7 | 18 of 18 | 18 of 18 consistent |
| P22 horizontal compactness | IDSSE | 4 / 7 | 11 of 11 | 6 of 11 agree, 5 disputed (below) |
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

## IDSSE P22: possession against the provider's flags

For each answer I measured, over the frames of `w` and of `n`, how often the provider says the other team has the ball and how often the ball is dead. 6 of the 11 answers agree: 4 have the other team's possession on 84 to 100% of both parts (two of those are mostly dead ball: away P1 2766 s has a 22 s stoppage in `w`, and home P2 1358 s a 46 s one in `n`), and 2 agree except for flicker of about 0.5 s (away P1 1996 s, away P2 1136 s). **5 are disputed.** Reading them against the events gives three causes:

1. **Our own touches that are not a pass, shot or tackle are ignored (3 answers: home P1 1746 s, away P2 755 s, away P2 1813 s).** IDSSE's `OtherBallAction` (287 events) is a touch such as a dribble or a first touch, and the loader keeps it as a non-controlling event (`docs/loader_tracking.md`, finding 3). So when we take the ball and our first recorded action is a touch, our possession starts late: the provider says we had the ball for 8 to 12 s before the interpreter does, and `w` or `n` wrongly runs through that time. Example: home P1 1746 s, we hold the ball from about 1735 s, and the interpreter has the opponent holding it until our pass at 1748.0.
2. **A tackle that did not change possession is counted as a regain (1 answer: home P1 527 s).** The IDSSE event is a ground tackle with `PossessionChange="false"`, and the loader marks it as a won tackle, which is a regain (1.8). Across the match, 54 of the 103 ground tackles with the winner off the ball and the loser on it have `PossessionChange="false"`. Using that flag is the likely fix, but it is a provider label, so it needs a decision (D-019, independence).
3. **The provider flag lags the event (1 answer: away P2 537 s).** The events have the opponent winning the ball at 537.3 s (`PossessionChange="true"`) and an interception at 539.0 s; the provider's flag changes at 539.6 s. Here I would trust the events, but I can't prove it without video.

Also in the two disputed answers that include a stoppage (away P2 755 s: the ball is dead 97% of `w`, and the throw-in is ours): the interpreter keeps possession with the team that touched it last, the provider gives it to the team awarded the restart. This is the dead-ball question from the Metrica check again, now with a case where the two readings give opposite teams.

These come from event timing and event coverage, not from the tracking arithmetic, which is correct on all 15 IDSSE answers.

## Not checked

- **P05, P15, P18, P21, P26, P28, P29, P30**, the other tracking queries (`docs/interpreter.md` lists them). Their counts are small, so they are a short job each; P21 takes 87 s a team.
- **P25 beyond `moving`:** `first_line` clusters the opponent into lines (`lowest_line`, 5 m gap), and the receipt is derived from a pass. Both need a hand reading of the rule.
- **P14's carrier rule** ("nearest player of the team in possession within 2 m", D-038). I check the runner is never within 2 m of the ball, which is stronger than needed, so it can't pass wrongly, but it would reject a correct answer where the runner is the carrier for a moment.
- **IDSSE event times** (late and noisy, 1.7; a fitted `event_time_offset` is still pending). Cause 3 may be partly this.
- **Other IDSSE queries and whether fixing causes 1 and 2 changes the answers.** I did not change the loader.
- **Completeness** of any query: only answers the interpreter printed were checked.
