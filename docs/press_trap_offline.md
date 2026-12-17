# Press-trap (P01) by hand: offline

Draft. The query is `queries/P01.pql`. The data is made up: it is the sequence in `press_trap_match` in `tests/test_interpreter.py`, so every result below can be checked by running the tests. A real match is traced at the end.

## The data

One period. We are US and attack toward +x. They (OPP) attack toward -x, so their own defensive third is `x >= 17.5` and their left is `y <= -11.33`.

| event | t (s) | team | type | from | to |
|---|---|---|---|---|---|
| e0 | 1 | OPP | pass | (30, -20) | (28, -22) |
| e1 | 2 | OPP | pass | (30, -20) | (28, -22) |
| e2 | 3 | OPP | pass | (30, -20) | (28, -22) |
| e3 | 5 | US | pressure | (28, -21) | |
| e4 | 10 | OPP | pass | (25, -25) | (40, -25) |
| e5 | 15 | US | recovery | (30, -20) | |

e5 has a freeze frame with the whole pitch visible. Four US players are at x = 35, 36, 37 and 38. The other six outfield players are at x = 10, and our goalkeeper is at x = -50. The ball is at e5's location, x = 30.

## Offline plan

Offline, the whole match is available before the query runs.

1. **Possessions.** One pass over the events in (period, t, seq) order. e0 starts a possession for OPP. e5 is a regain, so it starts one for US.
2. **Candidates.** One filter per step, using only tests on the event itself.
3. **Join.** Combine candidates in the order the steps allow.
4. **Condition.** Test `WHERE` on each combination. The frame is read only here.
5. **Selection.** Apply 4.6, then build the clip.

### Step 2: candidates

| step | test | candidates |
|---|---|---|
| `b` | OPP pass starting in their left build-up zone | e0, e1, e2, e4 |
| `p` | US pressure | e3 |
| `bp` | OPP pass within 45 degrees of straight back | e4 |
| `r` | US regain | e5 |

e0 to e2 are not back-passes: they move 2 m toward our goal and 2 m sideways, 135 degrees from straight back. e4 goes 15 m straight back, 0 degrees.

### Step 3: join

- `bp` = e4.
- `r` comes after `bp`: e5.
- `b` is every candidate from its first event up to `bp`, at least two. e4 is not included, because `bp` must come after `b`.
- `p` is every pressure after `b`'s first event and before `bp`.

| combination | `b` | `p` | `bp` | `r` |
|---|---|---|---|---|
| A | e0, e1, e2 | e3 | e4 | e5 |
| B | e1, e2 | e3 | e4 | e5 |

Starting at e2 gives only one build-up pass, so it is dropped.

### Step 4: condition

| condition | A and B |
|---|---|
| `r.location IN OppHalf@US` | x = 30 is in their half: true |
| `same_possession(b.first, bp)` | no US controlling event before e4: true |
| `gameclock(r) - gameclock(bp) <= 8s` | 15 - 10 = 5 s: true |
| `count(players(US, r.t) WHERE x > ball.x) >= 3` | 4 players are past x = 30: true |

### Step 5: selection and result

A and B end at the same event, so one is kept. Both are true, and A starts earlier. The result is **A, true**, with clip `[max(0, 1 - 2), 15 + 5]` = **0 s to 20 s**.

## The same query giving false and unknown

**False.** Move the recovery to t = 18.1. Then 18.1 - 10 = 8.1 s, more than 8, so both combinations fail and nothing is returned.

**Unknown.** Put only two US players past the ball (x = 31 and 32), and make the visible area a box from x = 25 to 33 and y = -25 to -15. Ten US players are listed and one is unseen. The unseen one could be past x = 30 or not, so the count is between 2 and 3. `>= 3` is **unknown**, and the match is returned as possible.

The unseen player here is the goalkeeper, who would not really be there. The rule does not know that: an unseen player may be anywhere outside the visible area (1.5).

## What this shows about the plan

- Only step 4 needs frames, and only for combinations that survive the join. Cheap event filters should run first.
- `same_possession` and the 8 s limit could be applied during the join to drop combinations earlier.
- Combination B is built and then discarded. Keeping only the earliest start for each `bp` would avoid it, but only after `WHERE` is known to hold for that start.

## On real data

P01 finds nothing on the default sample match (3795506). Run on all 51 Euro 2020 matches with 360 data, with each team as us, it returns 10 true and 4 unknown matches. Data: StatsBomb open data (attribution required, non-commercial use).

Two examples follow. Coordinates are in metres from the centre spot, with US attacking toward +x. Times are from the start of the half.

### Example 1: an edge case

**North Macedonia v Netherlands** (match 3788770), first half, with the Netherlands as US. The regain is only 1.4 m inside their half, and the query classifies it correctly. Event locations are tagged by hand, so an error of about that size could move it across the line.

| event (seq) | time | team | type | from | to |
|---|---|---|---|---|---|
| 493 | 10:43.0 | OPP | pass | (43.0, -15.4) | (37.0, -31.0) |
| 496 | 10:44.6 | US | pressure | (32.2, -31.2) | |
| 497 | 10:45.1 | OPP | pass | (37.0, -32.6) | (5.8, -31.0) |
| 498 | 10:46.5 | US | pressure | (5.0, -31.4) | |
| 501 | 10:48.5 | OPP | pass | (10.8, -33.1) | (19.2, -25.9) |
| 506 | 10:55.3 | US | recovery | (1.4, 19.0) | |

The table lists only the events that are part of the match, not everything that happened in between.

| step or condition | how it holds |
|---|---|
| `b` | 493 and 497 start in their left build-up zone (x >= 17.5, y <= -11.33) |
| `p` | 496 and 498 are after the first build-up pass and before the back-pass |
| `bp` | 501 goes 8.4 m toward their goal and 7.2 m across, 41 degrees from straight back |
| `r` | 506 is our recovery |
| `r.location IN OppHalf@US` | x = 1.4: true, the edge case |
| `same_possession(b.first, bp)` | true |
| 8 s limit | 10:55.3 - 10:48.5 = 6.8 s: true |
| 3 players ahead of the ball | in the freeze frame the ball is at x = 1.4; six visible US players are past it (x = 6.7, 6.8, 10.8, 15.7, 20.3, 25.6): true |

The result is **true**, with clip 10:41.0 to 11:00.3. Six visible players already settle the count, so unseen players cannot change it.

### Example 2: a regain well inside their half

**Russia v Denmark** (match 3788769), first half, with Russia as US.

| event (seq) | time | team | type | from | to |
|---|---|---|---|---|---|
| 47 | 1:31.4 | OPP | pass | (47.6, -25.5) | (44.4, -25.8) |
| 49 | 1:43.7 | OPP | pass | (39.7, -33.9) | (36.6, -23.7) |
| 52 | 1:44.5 | OPP | pass | (36.6, -24.5) | (35.7, -30.3) |
| 55 | 1:45.4 | OPP | pass | (35.7, -30.3) | (10.1, -15.1) |
| 56 | 1:47.4 | US | pressure | (7.0, -12.5) | |
| 59 | 1:47.9 | OPP | pass | (6.9, -13.4) | (11.1, -9.3) |
| 63 | 1:50.2 | US | recovery | (11.2, -5.7) | |

| step or condition | how it holds |
|---|---|
| `b` | 47, 49, 52 and 55 start in their left build-up zone (x >= 17.5, y <= -11.33) |
| `p` | 56 is after the first build-up pass and before the back-pass |
| `bp` | 59 goes 4.2 m toward their goal and 4.1 m across, 44 degrees from straight back, just inside the 45 degree limit |
| `r` | 63 is our recovery |
| `r.location IN OppHalf@US` | x = 11.2: true |
| `same_possession(b.first, bp)` | true |
| 8 s limit | 1:50.2 - 1:47.9 = 2.3 s: true |
| 3 players ahead of the ball | in the freeze frame the ball is at x = 11.2; three visible Russian players are clearly past it (x = 16.5, 20.0, 27.9): true |

The result is **true**, with clip 1:29.4 to 1:55.2.

What the data does not show: that the pressure *caused* the back-pass. The query tests only the order of the events.

Only four of the ten true matches have been read event by event, and none of the unknown ones.

**Checked against the StatsBomb files (Dec 15).** `tests/test_press_trap_real.py` reads matches 3788770 and 3788769 and checks every row of both tables (event, time, team, type, start and end location), the players ahead of the ball at the regain, and that the interpreter returns each match as true with the clip above. All agree. The test is skipped unless the two matches are downloaded (commands in its docstring). In 3788770 the interpreter finds a second press-trap, not traced here (Netherlands, second half, regain #2656 at about 18:40).

## Offline compilation

How a compiler could turn the query into one database query. This is a paper design for P3-a2; no compiler is built here.

| step | database operation |
|---|---|
| possessions | a window function marks each change of the controlling team; a running count numbers the possessions |
| candidates | one filtered table per step |
| join | join the first build-up pass, the back-pass and the regain; the lists `b` and `p` become a count and an `EXISTS` |
| condition | count the listed players in the frame, then add the unseen ones for the upper bound |
| selection | two `ROW_NUMBER` rankings: per ending event, then per start event |

Tables: `events(seq, period, t, team, type, subtype, outcome, x, y, end_x, end_y)`, `frame_players(seq, team, x)` and `frames(seq, hidden_ahead)`. Coordinates are in our view. `hidden_ahead` is how many unseen US players could be past the ball; it is worked out from the visible area before the query runs. The ball is at the regain's location.

```sql
WITH
-- 1. possessions: a new one starts when a controlling event is by the other team
ctl AS (SELECT seq, period, team, LAG(team) OVER (PARTITION BY period ORDER BY seq) AS prev
        FROM events
        WHERE type IN ('pass','shot','carry','clearance')
           OR (outcome = 'succeeded' AND (type IN ('recovery','interception','goalkeeper')
               OR (type = 'duel' AND subtype = 'tackle')))),
starts AS (SELECT seq, period FROM ctl WHERE prev IS NULL OR prev <> team),
ev AS (SELECT e.*, (SELECT COUNT(*) FROM starts s WHERE s.period = e.period AND s.seq <= e.seq) AS poss
       FROM events e),
-- 2. candidates: one filter per step (OPP attacks toward -x)
b  AS (SELECT * FROM ev WHERE team = 'OPP' AND type = 'pass' AND x >= 17.5 AND y <= -68.0/6),
p  AS (SELECT * FROM ev WHERE team = 'US'  AND type = 'pressure'),
bp AS (SELECT * FROM ev WHERE team = 'OPP' AND type = 'pass' AND end_x - x > 0 AND ABS(end_y - y) <= end_x - x),
r  AS (SELECT * FROM ev WHERE team = 'US' AND outcome = 'succeeded'
        AND (type IN ('recovery','interception') OR (type = 'duel' AND subtype = 'tackle'))),
-- 3. join: one row per (first build-up pass, back-pass, regain)
j AS (SELECT b0.seq AS b0, b0.t AS b0_t, bp.seq AS bp, r.seq AS r, r.t AS r_t
      FROM b AS b0
      JOIN bp ON bp.period = b0.period AND bp.seq > b0.seq AND bp.poss = b0.poss   -- same_possession
      JOIN r  ON r.period = bp.period AND r.seq > bp.seq
      WHERE r.x >= 0 AND r.t - bp.t <= 8                                             -- WHERE, on events
        AND (SELECT COUNT(*) FROM b  WHERE b.period = b0.period AND b.seq >= b0.seq AND b.seq < bp.seq) >= 2
        AND EXISTS (SELECT 1 FROM p  WHERE p.period = b0.period AND p.seq >  b0.seq AND p.seq < bp.seq)),
-- 4. condition: the frame at the regain, giving true / unknown (false rows are dropped)
ahead AS (SELECT j.*,
            (SELECT COUNT(*) FROM frame_players f JOIN ev ON ev.seq = f.seq
              WHERE f.seq = j.r AND f.team = 'US' AND f.x > ev.x) AS seen,
            (SELECT hidden_ahead FROM frames WHERE frames.seq = j.r) AS hidden
          FROM j),
m AS (SELECT *, CASE WHEN seen >= 3 THEN 'true' ELSE 'unknown' END AS truth
      FROM ahead WHERE seen + hidden >= 3),
-- 5. selection (4.6): one per ending event, then one per start event
per_end AS (SELECT *, ROW_NUMBER() OVER (PARTITION BY r ORDER BY truth <> 'true', b0, bp) AS n FROM m),
per_start AS (SELECT *, ROW_NUMBER() OVER (PARTITION BY b0 ORDER BY truth <> 'true', r) AS k
              FROM per_end WHERE n = 1)
SELECT b0, bp, r, truth, MAX(0, b0_t - 2) AS clip_start, r_t + 5 AS clip_end FROM per_start WHERE k = 1
```

Run in SQLite on the three versions above (not in DuckDB): base returns e0, e4, e5, true, 0 to 20 s; late returns nothing; hidden returns the same events as unknown. These match the interpreter.

Limits:
- It is written for P01. A general compiler needs a rule for each construct, and repetition with several lists, negation and state over time are harder.
- `hidden_ahead` hides the geometry. Computing it needs a polygon test that plain SQL does not have.
- It returns the first and last events of a match, not the full lists `b` and `p`.
- Three-valued logic is handled only for this one count. SQL `NULL` is not enough, because a count has a lower and an upper bound.

## To compare with the streaming walkthrough

Offline and streaming should both return A, true, with the same clip (4.7). Streaming can report it when e5 and its frame arrive and the clock has moved past t = 15. The clip's end, t = 20, is later than that.

The streaming walkthrough is in `press_trap_streaming.md`; it returns the same match.
