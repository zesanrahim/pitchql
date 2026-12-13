# Parser and evaluator (events + 360)

Zesan's Dec 9-12 task in `docs/schedule.md`. Built against Kieran's **draft** section 3 (branch `kieran/syntax-section`, commit b7205e7, not yet merged). Section 4 (meaning) isn't written yet. Every place where the interpreter had to choose a meaning is listed under "Choices the interpreter made", so section 4 can confirm or change each one. The interpreter must not define the language by accident.

## Run

```
python3 -m pitchql check queries/*.pql                          # parse + type check (section 2)
python3 -m pitchql run queries/P20.pql                          # sample match 3795506, US = both teams (D-003)
python3 -m pitchql run queries/P01.pql --include queries/lib/events.pql --match 3788741
python3 -m unittest discover tests                              # 20 tests
```

`run` options: `--data DIR`, `--match ID`, `--us home|away|both`, `--include LIB`, `--limit N`. Data download: `docs/loader_statsbomb.md`. Python 3.9, standard library only.

## Files

| file | what |
|---|---|
| `pitchql/syntax.py` | tokenizer, abstract syntax (3.1), parser for the concrete syntax (3.2) |
| `pitchql/types.py` | static checks from section 2: units (D-035), lists (2.4), argument types |
| `pitchql/evaluate.py` | possessions (1.8), three-valued logic and unseen players (1.5, D-027), step matcher, D-033 selection |
| `pitchql/__main__.py` | command line |
| `queries/lib/events.pql` | `regain`, `turnover` (new shared library) |
| `tests/test_interpreter.py` | hand-built matches (press-trap true / unknown / false, windows, repeats) and checks on the sample |

## What runs

- **Runs on StatsBomb:** event steps, repeated steps (`+`, `*`, `{n,}`), `AFTER` / `BEFORE`, `WHERE`, `WITHIN POSSESSION`, `FOR s IN {...}`, `NOT EXISTS ... BETWEEN`, `EXISTS` / `ALL` / `count` over event lists and 360 player sets, `max` / `min` / `mean` / `lowest` / `highest`, `DEFINE` (not `STATE`), `RETURN clip / instant / steps`.
- **Parses and type-checks, but not run (needs tracking):** `STATE` definitions, `speed`, `velocity`, `carrier`, `has_ball`, `closing_speed`, `player` steps. `possession` steps are not run yet either. The run stops with a "needs tracking" message rather than guessing.

## Choices the interpreter made (for section 4 to confirm or change)

1. **Default order (D-047).** A step without `AFTER` / `BEFORE` comes after *every* event of *every* earlier step, by (`period`, `t`, `seq`). In P01 that puts `bp` after the whole build-up, not only after the presses.
2. **`AFTER x` / `BEFORE y`.** If `x` is an event's own instant (`b.first`, `bp`), the comparison uses the total order and excludes `x` itself. If it's a computed clock instant (`r.t - 10s`), `AFTER` includes events at exactly that time and `BEFORE` excludes them.
3. **A repeated step binds every qualifying event between its neighbours** (D-033's "binds every event of that step inside the match"):
   - A first-step list starts at its earliest element and runs up to the next step written without an override.
   - A last-step list ends at its latest element.
   - A middle list is bounded by its neighbours or by `AFTER` / `BEFORE`.
   - Not supported yet: two repeated steps in a row, or a pattern with one repeated step only.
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
9. **Aggregates over `x` or `y` with unseen players** use the whole unseen area as the possible range, without checking the filter at each spot. This is always safe (it can only turn a definite answer into unknown) and keeps P09 and P24 under a minute. Counts still check each spot exactly, trying a coarse spread first so they usually stop early.
10. **Aggregates with unseen players** give a range. If the set may be empty, a comparison that would be true becomes unknown (D-022: a condition on none is false).
10. **In a `STATE` body, `t` names the frame's instant.** P21 and P22 need it to call `players(R, t)`, and Kieran's P14 uses `t` the same way.
11. **Two proposed instant parts: `.period` and `.clock`.** P21 needs "second half, after 35:00", and 2.5 has no way to say it.
12. **Definitions see only their inputs**, and repeated calls with the same inputs are computed once.
13. **`controlling(e)` and `change_of_holder(e)` are built-ins.** 1.8 computes possession from them before any query runs. `regain` and `turnover` are in `queries/lib/events.pql`. The regain rule is therefore written twice (Python and library), and a test checks that they agree on every event of the sample.
14. **`players(R, t)` at a computed instant** (not an event's own) has no 360 frame, so every player is unseen. On-pitch players come from the last event at or before `t`.

## Accepted on top of the first draft of 3.2 (now written into 3.2)

- `INCLUDE path;` (paths relative to `queries/`).
- Steps `p : player(...)`, `s : possession(...)`, and `m : some_state(p)` (binds an interval).
- A step's closing `;` may be dropped before `WHERE` / `RETURN` (P01).
- **Not accepted:** the body of `EXISTS x IN s WHERE ...` reaches only one comparison or `NOT`. To combine conditions, put them in brackets: `WHERE (a AND b)`. This makes the quantifier's reach visible. 3.2 doesn't say how far it reaches, so this is open.

## Status of every query (`python3 -m pitchql check`, Dec 11)

| result | patterns |
|---|---|
| OK, runs on StatsBomb | P07, P17, P19, P20, P23, P24 |
| OK, needs tracking | P18, P21, P22 |
| only missing `INCLUDE lib/events.pql;` | P01, P02 |
| type errors | P03 (`turnover` include; `forward_gain`, `ball_travel` not built in yet), P11 (`EXISTS e IN s` over a possession: 2.4 doesn't make a possession a list), P31 (`x.end` on an event, `dist`) |
| syntax not in 3.2 | P04, P05, P06, P08, P09, P10, P12 (`ZONE` in `lib/zones.pql`), P13, P14 (`THROUGHOUT r:`), P15, P16, P25, P26-P28 and P30 (`CLUSTER` in `lib/units.pql`), P29, P32 |

P25-P32 were checked from the unmerged `kieran/p25-p32-queries` branch. The constructs used most often that 3.2 lacks: `THROUGHOUT i: cond` and `EXISTS t IN r: cond` (colon form), `p.x(t)`, `ZONE` definitions, `CLUSTER`, `interval(...)` steps, and a possession used as a set. The freeze needs either these added to 3.2 or the queries rewritten.

**Changed in Kieran's file:** `queries/lib/runs.pql` `velocity(p).x > 0` became `> 0 m/s`, because D-035 rejects a unitless `0`. The alternative is a 2.2 rule that a bare `0` fits any measure. That's Kieran's call.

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

Times on this laptop are 0.1 s to about 60 s per query per team (P09 and P24 are the slowest). P08 takes about 73 s for Italy. Counts are cached by their inputs, because the lists in P08 overlap and the same count would otherwise be redone for every start event. The interpreter is naive on purpose.

**P20, the 3 matches the label doesn't have** (for Kevin's scoring; the query was *not* changed to fit the label):
- #1271: the receiver is fouled, keeps the ball, dribbles and shoots 9 s later.
- #2075: the receiver is fouled, then takes the free kick as a shot.
- #2638: an opponent's block and lost duel come between the pass and the shot.

A principled fix for the team to consider is to require the shot to be from open play.

**P01 finds no press-trap in 6 matches** (3795506, 3788741-44, 3788747; 12 runs). A hand check outside the interpreter agrees:
- 78 cases of our regain within 8 s of their back-pass.
- 3 of those also have 2+ build-up passes in their left defensive third in the same possession.
- 0 also have a recorded press between.

So the reading in `queries/P01.pql` is very strict. The matcher itself is tested on hand-built matches (true, unknown and false cases). For the Dec 13-14 run, Kieran may want to look at the "2+ passes in the left defensive third" choice.

## Loader changes in this branch

- Shots now get an outcome (Goal = succeeded, otherwise failed). Before, only goals had one.
- Goalkeeper actions get an outcome. Their details were never read before, because the JSON key is `goalkeeper`, not `goal_keeper`.
- Every event gets `restart` (open play unless a set piece, D-020). A turnover's first event is often a recovery, so 1.8's "open-play turnover" needs this.
