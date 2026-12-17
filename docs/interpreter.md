# Parser and evaluator (events, 360 frames and 25 Hz tracking)

Zesan's Dec 9-14 tasks in `docs/schedule.md`. Follows the frozen sections 1-4 of `docs/semantics.md` (freeze 2026-12-13). Where the interpreter had to choose something the semantics leaves open (a time step, a sampling grid), the choice is listed under "Choices the interpreter made", so the interpreter does not define the language by accident.

## Run

```
python3 -m pitchql check queries/*.pql                          # parse + type check (section 2)
python3 -m pitchql run queries/P20.pql                          # sample match 3795506, US = both teams (D-003)
python3 -m pitchql run queries/P01.pql --match 3788770 --us away
python3 -m pitchql run queries/P22.pql --source metrica           # tracking: Metrica Sample Game 1
python3 -m pitchql run queries/P14.pql --source idsse             # tracking: IDSSE Köln v Bayern
python3 -m unittest discover tests
```

`run` options: `--source statsbomb|metrica|idsse`, `--data DIR`, `--match ID`, `--us home|away|both`, `--include LIB`, `--limit N`. Data download: `docs/loader_statsbomb.md`, `docs/loader_tracking.md`. Python 3.9, standard library only.

## Files

| file | what |
|---|---|
| `pitchql/syntax.py` | tokenizer, abstract syntax (3.1), parser for the concrete syntax (3.2) |
| `pitchql/types.py` | static checks from section 2: units (D-035), lists (2.4), argument types |
| `pitchql/evaluate.py` | possessions (1.8), three-valued logic and unseen players (1.5, D-027), step matcher, D-033 selection |
| `pitchql/__main__.py` | command line |
| `queries/lib/events.pql` | `regain`, `turnover` (new shared library) |
| `tests/test_interpreter.py` | hand-built matches (press-trap true / unknown / false, windows, repeats, lines) and checks on the sample |
| `tests/test_tracking_eval.py` | a made-up 25 Hz match: `STATE` with `FOR` / `BRIDGE` / unknown frames, speed, carrier, `has_ball`, player and possession steps |

## What runs

- **Everywhere:** event steps, repeated steps (`+`, `*`, `{n,}`), `AFTER` / `BEFORE`, `WHERE`, `WITHIN POSSESSION`, `FOR s IN {...}`, `NOT EXISTS ... BETWEEN`, `EXISTS` / `ALL` / `count` over event lists and player sets, `max` / `min` / `mean` / `sum` / `lowest` / `highest` / `lowest_line` / `highest_line`, `DEFINE`, `RETURN clip / instant / steps`, `player` and `possession` steps (4.5, D-067).
- **On tracking (Metrica, IDSSE):** `STATE` definitions and state steps (4.5), `speed`, `velocity`, `position`, `carrier`, `has_ball`, `closing_speed`, and a player standing for its position (D-060).
- **On StatsBomb:** a query that uses `STATE` or a tracking function stops with "needs tracking" rather than guessing. `position(p, t)` and a player used as a position give unknown there (D-061: 360 frames do not identify players).

## Choices the interpreter made (for section 4 to confirm or change)

1. **Default order (D-047).** A step without `AFTER` / `BEFORE` comes after *every* event of *every* earlier step, by (`period`, `t`, `seq`). In P01 that puts `bp` after the whole build-up, not only after the presses.
2. **`AFTER x` / `BEFORE y`.** If `x` is an event's own instant (`b.first`, `bp`), the comparison uses the total order and excludes `x` itself. If it's a computed clock instant (`r.t - 10s`), `AFTER` includes events at exactly that time and `BEFORE` excludes them.
3. **A repeated step binds every qualifying event between its neighbours** (D-033's "binds every event of that step inside the match"):
   - A first-step list starts at its earliest element and runs up to the next step written without an override.
   - A last-step list ends at its latest element.
   - A middle list is bounded by its neighbours or by `AFTER` / `BEFORE`.
   - Not supported yet: two repeated steps in a row (an error, not a wrong answer).
4. **A list member whose test is unknown** is kept as possible, and only what depends on it becomes unknown (now written in 4.2).
5. **D-033 as written.** One match per ending event (true first, then earliest start, then lowest `seq` per step), then one per start event (true first, then earliest end; 4.6, D-069).
   - Side effect: without a time window, "earliest start" pulls every match back to the first possible start in the period. P01 with no `WHERE` gives only 2-3 matches per team.
   - So D-033 assumes every pattern bounds its span, with a window or a possession condition.
6. **`NOT EXISTS ... BETWEEN a AND b` (D-050).** The window is by the clock and includes both ends (1.7 rule 2), so tie order cannot flip it. Events bound to the pattern's own steps are skipped: otherwise P20's window `BETWEEN p AND s` would find the pass `p` itself.
7. **`WITHIN POSSESSION`.** Every event bound by a step, list members included, is in one possession (1.8).
8. **Unseen players (1.5, D-027).** "Every placement" is approximated by a 1 m grid of points on the pitch outside `visible_area`.
   - A region thinner than 1 m outside the view can be missed, giving a definite answer where the exact rule gives unknown.
   - When a filter doesn't look at position (e.g. `WHERE NOT keeper`), one point is enough, and `x` / `y` extremes come from the grid's bounds.
   - An unseen keeper is counted only when no keeper is listed.
9. **Aggregates over `x` or `y` with unseen players** use the whole unseen area as the possible range, without checking the filter at each spot. This is always safe (it can only turn a definite answer into unknown). Counts still check each spot exactly, trying a coarse spread first so they usually stop early.
   - **Before any spot is tried, the filter is evaluated once with the position unknown.** Three-valued logic is monotone (2.3): if the answer is already true or false with the position unknown, it is the same at every spot. This skips the scan for an unseen keeper in a `WHERE NOT keeper` set, and brought P09 from over 90 s to about 35 s.
   - It also made one answer more precise. Before, an unseen keeper was counted as a possible member of a `NOT keeper` set in aggregates. On the first 800 events of match 3795506 (England as US), P09 lost 2 unknown matches that are really false; every other answer was the same (checked on P09, P17, P24, both teams).
   - **Lines (`lowest_line`, `highest_line`, D-062) are not monotone.** An unseen player in the middle can join two lines. So each unseen group is tried every 1 m across its range (all together, or spread evenly). Above 20,000 placements the result falls back to the widest safe range.
10. **Aggregates with unseen players** give a range. If the set may be empty, a comparison that would be true becomes unknown (D-022: a condition on none is false).
10. **In a `STATE` body, `t` names the frame's instant.** P21 and P22 need it to call `players(R, t)`, and Kieran's P14 uses `t` the same way.
11. **Two proposed instant parts: `.period` and `.clock`.** P21 needs "second half, after 35:00", and 2.5 has no way to say it.
12. **Definitions see only their inputs**, and repeated calls with the same inputs are computed once.
13. **`controlling(e)` and `change_of_holder(e)` are built-ins.** 1.8 computes possession from them before any query runs. `regain` and `turnover` are in `queries/lib/events.pql`. The regain rule is therefore written twice (Python and library), and a test checks that they agree on every event of the sample.
14. **`players(R, t)` at a computed instant** (not an event's own) has no 360 frame, so every player is unseen. On-pitch players come from the last event at or before `t`.

**Tracking (added Dec 15):**

15. **`speed` and `velocity` are a backward difference over 5 frames (0.2 s at 25 Hz)**, forward in the first 0.2 s of a period. D-025 leaves the time step open. 0.2 s smooths frame-to-frame jitter, and backward keeps it causal (no future frames, so a streaming run gets the same value). A missing position anywhere in the 5 frames gives unknown.
16. **`carrier(t)` (D-038)** uses the possession (1.8) that contains `t`, so possession comes from the source's events, and `carrier_radius` = 2 m. If the ball or a player of that team has no position, the answer is unknown.
17. **`has_ball(R)` at `t`** is true when the possession containing `t` is `R`'s. Between possessions (after a period's last event) it is false.
18. **A `STATE` is evaluated at every frame of every period**, then cut into runs, then `BRIDGE` (only across frames that are all false, D-059), then `FOR`. A state step binds each definite interval that passes `FOR`, with value true; a possible interval with none inside it is bound once, with value unknown (4.5). Intervals are `[first frame, last frame + 0.04 s)` (1.10).
19. **`e.player` and `e.recipient` remember their event's time**, so `distance(e.player, x)` uses the frame at `e.t` (D-060). Elsewhere a player stands for its position at the current frame: `t` in a `STATE` body, or the event a step test is about.
20. **A `player` step runs over every player of the match:** starters, substitutes from lineup changes, and everyone the tracking lists.
21. **Metrica has no `receipt` events (D-019).** The loader derives one from each completed pass: the receiver (`To`), at the pass's `End Time`, at its end point. IDSSE gives a recipient but no arrival time or place, so IDSSE has no receipts and P25 finds nothing there.

## Accepted on top of the first draft of 3.2 (now written into 3.2)

- `INCLUDE path;` (paths relative to `queries/`).
- Steps `p : player(...)`, `s : possession(...)`, and `m : some_state(p)` (binds an interval).
- A step's closing `;` may be dropped before `WHERE` / `RETURN` (P01).
- **Not accepted:** the body of `EXISTS x IN s WHERE ...` reaches only one comparison or `NOT`. To combine conditions, put them in brackets: `WHERE (a AND b)`. This makes the quantifier's reach visible. 3.2 doesn't say how far it reaches, so this is open.

## Status of every query (Dec 15)

All 32 pass `python3 -m pitchql check` (CI checks this), and **all 32 now run** on at least one source. Counts are matches (true + unknown) for each team as `US`.

**On StatsBomb, match 3795506 (Italy / England):**

| query | Italy | England | | query | Italy | England |
|---|---|---|---|---|---|---|
| P01 | 0 | 0 | | P13 | 4 | 4 |
| P02 | 44 | 43 | | P16 | 8 (all unknown) | 0 |
| P03 | 10 | 17 | | P17 | 24 (8 true) | 24 (7 true) |
| P04 | 3 | 1 | | P19 | 185 (7 true) | 159 (2 true) |
| P06 | 3 | 5 | | P20 | 14 | 2 |
| P07 | 13 | 15 | | P23 | 2 | 0 |
| P08 | 83 (all unknown) | 101 (all unknown) | | P24 | 32 (7 true) | 41 (4 true) |
| P09 | 1436 (3 true) | 830 (0 true) | | P27 | 1250 (134 true) | 702 (56 true) |
| P10 | 14 | 5 | | P31 | 35 | 53 |
| P11 | 30 | 28 | | P32 | 14 | 26 |
| P12 | 10 | 5 | | | | |

P01 also runs on matches 3788770 (2 true, Netherlands as `US`) and 3788769 (1 true, Russia), the two traced by hand in `docs/press_trap_offline.md`; every traced event, time, location and player count matches the data.

**On tracking (needs `STATE` or a tracking function):**

| query | Metrica Sample Game 1 (home / away) | IDSSE J03WMX (Köln / Bayern) | time per team |
|---|---|---|---|
| **P14** run in behind (demo, D-065) | 4 / 5 | 1 / 3 | 55 s |
| **P22** horizontal compactness (demo) | 11 / 7 | 4 / 7 | 23 s |
| **P25** movement to receive (demo) | 7 / 5 | 0 / 0 (IDSSE has no receipts, choice 21) | 20 s |
| P05 low block | 36 (home) | | 19 s |
| P15 run ahead of the ball | 28, 2 unknown (home) | | 23 s |
| P18 third-man run | 12 / 1 | | 19 s |
| P21 drop when leading late | 0 (home) | | 87 s |
| P26 in-to-out movement | 3 (home) | | 18 s |
| P28 come and go | 0 (home) | | 39 s |
| P29 pushing the line | 0 (home) | | 19 s |
| P30 offside to onside | 2 (home) | | 21 s |

Every tracking answer is true: tracking sees the whole pitch, so unknown only comes from a missing position (P15's 2). These are not checked against labels; Kevin's hand check of the tracking results (Dec 15-16) is the check.

**Hand check done** (`docs/handcheck_tracking.md`): the geometry and speed of every P14 and P22 answer, and the P25 `moving` state, are correct on both sources. On IDSSE, 5 of the 11 P22 answers are disputed by the provider's possession flags, because the interpreter ignores our own `OtherBallAction` touches and counts a tackle with `PossessionChange="false"` as a regain. On Metrica, 5 of the 18 P22 answers lean on a stoppage counting as the other team having the ball. The other tracking queries (P05, P15, P18, P26, P30, and the empty P21, P28, P29) are checked on Metrica too: all their answers verify, apart from the possession parts. P28 returns nothing because no backward run is followed by a forward run within 0.5 s (the closest is 0.84 s; at a 1 s limit the query would give 2 answers). Label scores for the event queries are in `docs/scoring.md`.

## Results on the sample matches (StatsBomb Euro 2020, both teams as `US`)

Match 3795506 (Italy v England):

| query | Italy as US | England as US | label check |
|---|---|---|---|
| P17 underloaded press | 24 (8 true) | 24 (7 true) | no label |
| P19 through ball | 185 (7 true) | 159 (2 true) | all 6 labelled through balls are true or unknown, none false. Most are unknown because their deepest defender is often off camera |
| P20 shot assist | 14 (14 true) | 2 (2 true) | finds all 13 labelled; 3 more, see below |
| P23 collective counter-press | 2 (2 true) | 0 | no label |
| P24 passing through the press | 32 (4 true) | 41 (4 true) | no label |
| P01 press-trap | 0 | 0 | hand check agrees, see below |

Times on this laptop are 0.1 s to about 35 s per query per team on StatsBomb (P09 and P27 are the slowest), and up to 90 s on tracking (P21). Counts are cached by their inputs, because the lists in P08 overlap and the same count would otherwise be redone for every start event. The interpreter is naive on purpose.

**P20, the 3 matches the label doesn't have** (for Kevin's scoring; the query was *not* changed to fit the label):
- #1271: the receiver is fouled, keeps the ball, dribbles and shoots 9 s later.
- #2075: the receiver is fouled, then takes the free kick as a shot.
- #2638: an opponent's block and lost duel come between the pass and the shot.

A principled fix for the team to consider is to require the shot to be from open play.

**P01 finds no press-trap in 6 matches** (3795506, 3788741-44, 3788747; 12 runs). A hand check outside the interpreter agrees:
- 78 cases of our regain within 8 s of their back-pass.
- 3 of those also have 2+ build-up passes in their left defensive third in the same possession.
- 0 also have a recorded press between.

So the reading in `queries/P01.pql` is strict, but not empty: on matches 3788770 and 3788769 it finds 3 press-traps (above), including both real-match examples in `docs/press_trap_offline.md`. The matcher is also tested on hand-built matches (true, unknown and false cases).

## Loader changes (Dec 11)

- Shots now get an outcome (Goal = succeeded, otherwise failed). Before, only goals had one.
- Goalkeeper actions get an outcome. Their details were never read before, because the JSON key is `goalkeeper`, not `goal_keeper`.
- Every event gets `restart` (open play unless a set piece, D-020). A turnover's first event is often a recovery, so 1.8's "open-play turnover" needs this.
