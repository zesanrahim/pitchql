# Tracking loaders (Metrica, IDSSE)

Bashir's Dec 9-10 task in `docs/schedule.md`, done by Zesan on Dec 13. Code: `pitchql/load_metrica.py`, `pitchql/load_idsse.py`, and the shared 25 Hz store `Tracking` in `pitchql/model.py`.

## Run

```
# Metrica Sample Game 1 into data/metrica (git-ignored)
M=https://raw.githubusercontent.com/metrica-sports/sample-data/master/data/Sample_Game_1
for f in RawEventsData RawTrackingData_Home_Team RawTrackingData_Away_Team; do
  curl -sSfL -o data/metrica/Sample_Game_1_$f.csv $M/Sample_Game_1_$f.csv; done

# IDSSE match J03WMX (Köln v Bayern) into data/idsse; positions are 418 MB
F=https://ndownloader.figshare.com/files
curl -sSfL -o data/idsse/matchinfo_J03WMX.xml $F/51643475
curl -sSfL -o data/idsse/events_J03WMX.xml    $F/51643493
curl -sSfL -o data/idsse/positions_J03WMX.xml $F/51643514

python3 -m pitchql.load_metrica data/metrica 1          # summary, 3.5 s
python3 -m pitchql.load_idsse data/idsse J03WMX         # 10 s first time, then 0.2 s from cache
python3 -m unittest discover tests
```

File hashes match `docs/data_preview.md`. In code: `load_match(dir, 1 | "J03WMX", us="home" | "away")`. Both return the same `Match` as the StatsBomb loader, with `frames360` empty and `tracking` set.

## The 25 Hz store

A match has about 145,000 frames with 22 players each. As Python objects that is about 1 GB, so `Tracking` keeps one array of x and one of y per player per period, and builds a `Frame` only when asked:

- `m.tracking.frame_at(period, t)` gives the last frame at or before `t` (1.7), or none before the first frame.
- `m.tracking.frame(period, i)` gives frame `i`. `periods[p].t(i)` is its game-clock time.
- Frames have `seen` = the whole pitch and `kind = "tracking"`. Players carry their ids (1.5).
- A player is listed from their first to their last frame with a position in that period (1.3). A gap inside that span gives `loc` unknown. Outside it the player is not listed.
- Coordinates are canonical for the run's binding (1.6). `rebind("away")` mirrors without reloading.

## What each loader does

| step | Metrica | IDSSE |
|---|---|---|
| coordinates (1.6) | `x = (x - 0.5) * 105`, `y = (0.5 - y) * 68`, then mirrored in periods where US attacks -x | events `x - 52.5`, `y - 34`; tracking already centred; mirrored in periods where US attacks -x |
| direction | a team attacks +x in a period if its players' mean x is below 0 | `KickOff` `TeamLeft` attacks +x (verified in 1.6) |
| clock (1.7) | `t` = `Time [s]` minus the period's first frame time (so the first frame is 0.04) | `t` = wall time minus that period's `KickOff` time |
| event order (1.7) | file order | sorted by time, then `EventId` |
| starters, keepers (D-014) | on the pitch at the first frame; keeper = the player deepest toward their own goal in period 1 (inferred) | match info `Starting`, `PlayingPosition="TW"`; a substitute keeper from `Substitution PlayingPosition="TW"` |
| lineup changes (D-016) | from first / last frame with a position; keyed so the change applies to every event at or after that frame | `Substitution` events, at their place in the order |
| `restart` | a `SET PIECE` row is applied to the same player's next event (often a few frames later), then dropped | the wrapper element (`ThrowIn`, `FreeKick`, `CornerKick`, `GoalKick`, `KickOff`, `Penalty`) |

**Event types (D-019):**

| shared type | Metrica | IDSSE |
|---|---|---|
| `pass` | `PASS` (succeeded); `BALL LOST` / `BALL OUT` with an end point (failed); subtype `cross` | `Play`, outcome from `Evaluation`, subtype `cross` for `Cross`; recipient only if completed |
| `shot` | `SHOT`, succeeded if the subtype has `GOAL` | `ShotAtGoal`, succeeded if `SuccessfulShot` |
| `recovery` | `RECOVERY`, subtype `interception` | `BallClaiming`, subtype `interception` for `InterceptedBall` |
| `duel` | `CHALLENGE`; subtype `tackle` / `aerial` / `ground` / `dribble`; won = succeeded | `TacklingGame` gives **two** events, winner succeeded and loser failed; `tackle` when the winner was without the ball on the ground |
| `clearance` | `CLEARANCE` subtypes | none |
| `miscontrol` | `BALL LOST` with no end point | none |
| `foul`, `foul_won` | `FAULT RECEIVED` gives `foul_won` only | `Foul` gives both |
| `receipt` | derived from each completed `PASS` (receiver, end time, end point) | none |
| others | `card` | `card`, `substitution`, and the rest as snake_case (`other_ball_action`, `offside`, ...) |

## Checks (tests in `tests/test_load_tracking.py`)

- **Direction:** every shot is at +x for US and -x for OPP, in both periods and both bindings (Metrica 24 shots, IDSSE 21).
- **IDSSE result:** goals from shot outcomes give 1:2, the match info result.
- **Metrica:** all 77 `SET PIECE` rows attach to an event. 3 substitutions a side. Inferred keepers are `Player11` and `Player25`.
- **Events line up with tracking (IDSSE):** the passer's tracked position is a median 2.65 m from the pass location (90th percentile 6.4 m). Shifting the clock by ±0.2 s or more makes it worse, so the two clocks agree.
- **Synthetic:** last-frame-at-or-before, on-pitch span, NaN as unknown, and `rebind`.

## Findings for the team

1. **IDSSE `Delete` events don't match any event id.** The 108 deletes have their own ids, so the file already has the deletions applied. 1.4's "apply them at load" just means dropping them.
2. **Neither source has `pressure` or `carry` events, and IDSSE has no pass or shot end location** (`end_location` is unknown, D-022). D-019 says these are derived from tracking. That isn't done. Until it is, pressure-based patterns (P01, P23) find nothing on these sources, and P31 gives unknown on IDSSE.
   - **Metrica `receipt` events are derived from completed passes** (Dec 15): the receiver, at the pass's `End Time`, at its end point. They are not in the source as events, but every field comes from the source's own pass row. IDSSE gives a recipient but not when or where the ball arrived, so it has no receipts (P25 finds nothing there).
3. **IDSSE `OtherBallAction`** (287 events, a touch that is neither a pass nor a shot) is kept as `other_ball_action`. It isn't a controlling event (1.8), so possessions on IDSSE are built from fewer events than on StatsBomb.
4. **Metrica y direction is from the README** (0,0 top left), not measured. The shot check confirms x but not y. P04 and P31 (left / right) inherit this.
5. **The ball is a median 5.5 m from the IDSSE pass location at the event time**, against 2.65 m for the passer. Either the event clock is slightly before the kick, or the ball track lags. This matters for `ball(t)` at a pass, so it's worth a look in the viewer.
6. **IDSSE's own speed (`S`) and possession flags (`BallPossession`, `BallStatus`) are not loaded.** Speed is computed from positions (1.5, D-025), and possession flags are provider labels (independence rule).
