# StatsBomb loader (events + 360)

Code: `pitchql/model.py` (shared data model, for every source) and `pitchql/load_statsbomb.py`.

## Run

```
# fetch the sample match into data/statsbomb (git-ignored)
B=https://raw.githubusercontent.com/statsbomb/open-data/master/data
curl -sSfL -o data/statsbomb/events_3795506.json $B/events/3795506.json
curl -sSfL -o data/statsbomb/360_3795506.json    $B/three-sixty/3795506.json
curl -sSfL -o data/statsbomb/matches_55_43.json  $B/matches/55/43.json

python3 -m pitchql.load_statsbomb data/statsbomb 3795506   # summary and checks
python3 -m unittest discover tests                          # 7 tests
```

In code: `load_match("data/statsbomb", 3795506, us="home")`. `us` is `"home"`, `"away"` or a team id (D-003). Run once per binding to cover both teams.

## What it does (rule in `docs/semantics.md`)

| step | rule |
|---|---|
| drops period 5 | D-004 |
| `t` = `timestamp` in seconds, `seq` = `index`, events sorted on (`period`, `t`, `seq`) | 1.7 |
| `team` is `US` / `OPP` from the binding | D-003, D-008 |
| coordinates to canonical metres, +x toward the goal `US` attacks; `OPP` events mirrored in x and y | 1.6 |
| event types mapped to one vocabulary (`pass`, `pressure`, `recovery`, ...); others become snake_case | D-019 |
| fields `location`, `end_location`, `outcome` (succeeded / failed / none), `recipient` (none if the pass failed), `restart`, `subtype` (`cross` on passes, duel type on duels) | D-020, D-022 |
| StatsBomb labels (`counterpress`, `shot_assist`, technique, possession id, ...) kept in `extra` only, for scoring; queries must not read them | 1.4, 1.8, independence rule |
| `players(R, key)`: starters, then substitutions, Player Off / On, red cards, keeper changes, each from the next event in the order | 1.3, D-015, D-016 |
| 360 frame: event's time, ball = event location, `seen` = visible area, `teammate` turned into `US` / `OPP` from the actor's team | 1.5, D-026 |
| `unseen(m, event, R)`: players of `R` on the pitch minus those listed | 1.11, D-027 |

## Findings on match 3795506 (Italy v England, Euro 2020 final)

1. **Timestamp jumps (1.7 "fix 3 timestamps").** The 3 are `Ball Receipt*` events just before `Half End` (index 1908, 3707, 4770), stamped about 0 s. Fixed by giving them the previous event's time (raw value kept in `extra["t_raw"]`).
2. **No ball in 360 frames (D-026 "to verify").** Confirmed: entries have only `teammate`, `actor`, `keeper`, `location`.
3. **Frame coverage.** 4,303 frames for 4,772 events (periods 1-4). Every frame has exactly one `actor`.
4. **Some frames do not fit their event (new, needs a team decision).** In 287 frames (6.7%) the `actor` is not within 3 units of the event location. In 191 of them the actor sits at the *mirrored* location. Many are paired events (Duel, Foul Won, Dribbled Past, Dispossessed, failed Ball Receipt). The frame looks like the opponent's view, with the opponent flagged as actor. The loader **blanks** these frames (`seen` empty, note `actor_not_at_event_location`). By 1.5, every position condition on those events is then unknown, never wrong. Possible alternative: re-orient them, if we can prove which way they are flipped.
5. **Listed players outside `visible_area` (D-027 "to verify").** 746 of 55,037 listed positions lie outside their own polygon. The median is 0.5 m outside and 290 are more than 1 m out. So the polygon is drawn a bit tight. This doesn't break the 1.5 rule (listed players count wherever they are), but "the 360 list is complete inside the visible area" can't be checked without tracking for the same match.
6. **Checks that pass.** Keeper passes average x = -43 m for `US` and +40 m for `OPP`, so the orientation is right. No frame lists more players of a team than are on the pitch. 11 players and 1 keeper per side throughout (no red cards).

## Not done yet

- Score at an instant (D-006) is in the evaluator (`score(R, t)`), not the loader. Own goals use `own_goal_for`; none occur in the sample.
- Possession (1.8) and the `regain` / `turnover` tests are in the evaluator: see `docs/interpreter.md`.
