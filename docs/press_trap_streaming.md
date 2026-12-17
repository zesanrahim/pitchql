# Press-trap (P01) by hand: streaming, and a streaming compilation design

Draft. The query is `queries/P01.pql`. The data is the same made-up match as in `press_trap_offline.md` (`press_trap_match` in `tests/test_interpreter.py`), so the two walkthroughs can be compared line by line. Section 5 is a paper design for P3-a2; no compiler is built. Section 8 describes a small check in code: `tests/test_press_trap_stream.py`.

The claim to test (semantics 4.7): a streaming run returns the same matches, with the same truth values and clips, as the offline run. It only knows them later.

## 1. What a streaming run is allowed to see

- Events arrive one at a time in the order (`period`, `t`, `seq`, 1.7). A 360 freeze frame arrives with its own event. Nothing from the future is read (Tier-1, 1.7).
- The clock (`W`, the *watermark*) is the largest `t` seen so far. It moves forward only.
- A decision about time `t` is final only once `W > t`, because events tied at `t` can still change the order inside the tie (4.7, last bullet).
- A match that is reported is never withdrawn if it is true. An unknown one may be replaced by a true one from the same start event (4.6, D-069).

## 2. The data, as an arrival trace

Same six events as the offline walkthrough. We are US and attack toward +x. Their defensive third is `x >= 17.5`, their left is `y <= -11.33`.

| arrives | event | t (s) | team | type | from | to |
|---|---|---|---|---|---|---|
| 1st | e0 | 1 | OPP | pass | (30, -20) | (28, -22) |
| 2nd | e1 | 2 | OPP | pass | (30, -20) | (28, -22) |
| 3rd | e2 | 3 | OPP | pass | (30, -20) | (28, -22) |
| 4th | e3 | 5 | US | pressure | (28, -21) | |
| 5th | e4 | 10 | OPP | pass | (25, -25) | (40, -25) |
| 6th | e5 | 15 | US | recovery | (30, -20) | |

e5 comes with its freeze frame: the whole pitch is visible; US players at x = 35, 36, 37, 38 and six at x = 10, goalkeeper at x = -50. The ball is at e5's location, x = 30 (1.5, "360 frames take their event's ball position").

## 3. What the matcher remembers

A streaming matcher cannot keep the whole match. For P01 it keeps six things. Section 5 says why these are enough.

| register | meaning |
|---|---|
| `holder` | the team that holds the ball now (1.8) |
| `b_first` | the first build-up pass of the current possession |
| `b_n` | how many build-up passes so far in this possession, stopping at 2 (the query asks for 2 or more) |
| `last_p` | the latest pressure by us |
| `pending` | back-passes that could still be followed by a regain in time. Each is (event, t, `b_first` at that moment) |
| `reported` | start events already reported, with their truth value and ending regain |

## 4. The walkthrough, event by event

For each arriving event, the matcher does these things in this order:

1. **Clock.** Drop every `pending` back-pass whose `t + 8 s` is before the event's `t`.
2. **Possession.** If the event is a controlling event by the team that does not hold the ball (1.8), that team becomes `holder` and `b_first`, `b_n` are cleared.
3. **Regain.** If it is our regain: try to close a match (4.1 to 4.6).
4. **Back-pass.** If it is an opponent pass within 45 degrees of straight back: it joins `pending` if the registers *as they were before this event* say there are 2 or more build-up passes and a pressure after the first one.
5. **Build-up pass.** If it is an opponent pass starting in their left build-up zone: update `b_first` and `b_n`.
6. **Pressure.** If it is our pressure: `last_p` = this event.

Step 4 comes before step 5 because `bp` has to come after the build-up (4.2): e4 starts in the zone as well, but it cannot be one of its own build-up passes.

| after event | `holder` | `b_first` | `b_n` | `last_p` | `pending` | what happened |
|---|---|---|---|---|---|---|
| (start) | none | none | 0 | none | empty | |
| e0 (t 1) | OPP | e0 | 1 | none | empty | first controlling event of the period starts their possession. In the zone: build-up pass. Not a back-pass: it goes 2 m toward our goal, 135 degrees from straight back |
| e1 (t 2) | OPP | e0 | 2 | none | empty | build-up pass |
| e2 (t 3) | OPP | e0 | 2 | none | empty | build-up pass; the count stays at 2 |
| e3 (t 5) | OPP | e0 | 2 | e3 | empty | our pressure: not controlling, so no possession change |
| e4 (t 10) | OPP | e0 | 2 | e3 | (e4, 10, e0) | back-pass, 0 degrees. Before e4: `b_n` = 2, and `last_p` = e3 is after `b_first` = e0, so it joins `pending`. Then it is also counted as a build-up pass, which changes nothing |
| e5 (t 15) | US | none | 0 | e3 | (e4, 10, e0) | see below |

**e5.** (1) The clock: 15 is not after 10 + 8 = 18, so e4 stays. (2) Our recovery is a controlling event by the team that does not hold the ball: `holder` = US, build-up registers cleared. (3) It is our regain. `r.location IN OppHalf@US`: x = 30, true. The back-pass window: 15 - 10 = 5 s, at most 8, true. Players ahead of the ball: the frame lists 4 US players past x = 30 and no unseen players, so the count is 4 and `>= 3` is true. One pair is possible, (e0, e4), so that is the match for this ending event. `reported` has no entry for e0, so the match is reported: **true, `b` starts at e0, `bp` = e4, `r` = e5, clip [max(0, 1 - 2), 15 + 5] = 0 s to 20 s**. `reported[e0]` = (true, e5).

**Result: the same as offline** (A, true, clip 0 to 20 s, 4.7).

### When it is reported

- The registers say the match is complete at e5. But a tied event at `t` = 15 could still arrive, so e5 is not final until `W > 15`. It is reported at the first item with `t > 15`, or at the end of the period (nothing else arrives in this made-up match). Section 5.5 describes how the tie hold-back is built.
- The clip ends at 20 s. The match is reported before the clip has been played out. A consumer that wants video has to wait until `W >= 20`.
- `pending` keeps e4 until `W > 18`, and `reported[e0]` as long as e4 is pending. After that both are dropped. Nothing is kept per match.

### What the matcher did not do

It never built the combination B (build-up from e1). Offline, B is built and then discarded (offline walkthrough, "What this shows about the plan"). The streaming matcher keeps only the earliest build-up pass of the possession, `b_first`. This is allowed here, and the argument is in 5.4.

## 5. Streaming compilation design

How a compiler could turn a PitchQL pattern into a streaming matcher. P01 is worked in full, and 5.6 says what the other constructs would need.

### 5.1 Pipeline

```
source adapters -> tie hold-back -> derived streams -> pattern machine -> selector -> output
 (StatsBomb,        (reorder by       (possession,       (registers,       (4.6: one per   (match, upgrade,
  IDSSE, Metrica)    watermark)        events from        timers,           end, one per    settled)
                                       tracking)          conditions)       start)
```

- **Adapters** convert to the shared event and frame shapes (1.4, 1.5, 1.6). Orientation is mirrored per team; this is a pure function of the event and the team that attacks +x in that half.
- **Tie hold-back** keeps events with the same `t` in a small buffer and releases them in (`t`, `seq`) order once `W > t`. Everything after it can assume a clean order. If a source already delivers tied events in `seq` order and promises to (the StatsBomb event feed does), the buffer can be dropped and events are released at once. Its price is that every event is delayed until the next different `t` arrives.
- **Derived streams** are computed from the data, in order, without looking ahead: possession (1.8), `controlling`, `regain`, `turnover`. They are the same definitions as offline.
- **Pattern machine** is the compiled part. State is a fixed set of registers per pattern (5.2).
- **Selector** applies 4.6 (5.5).

### 5.2 P01 compiled: registers and rules

The registers are the ones in section 3. The rules are the six steps in section 4. Written as a table the compiler could produce:

| event class | guard | action |
|---|---|---|
| any | `pending` has an entry with `t + 8 < W` | drop it |
| controlling, by the team not holding the ball | | `holder` = its team; clear `b_first`, `b_n` |
| our regain, `r.location IN OppHalf@US` | `pending` not empty and the frame count could reach 3 | close (5.5) |
| their pass, within 45 degrees of back | `b_n >= 2` and `last_p` after `b_first` | add (event, `t`, `b_first`) to `pending` |
| their pass, in `LeftBuildupThird@OPP` | | `b_first` = it if none; `b_n` = `min(2, b_n + 1)` |
| our pressure | | `last_p` = it |

The window `gameclock(r) - gameclock(bp) <= 8s` is not a guard on `r`. It is the timer on `pending`: an entry exists exactly while `r` could still be in time. The test `r.t - bp.t <= 8` then holds for every entry present, so there is nothing to compute at `r`. The boundary is inclusive (the offline test uses 18.0 to check this): an entry is dropped only when `W > t + 8`.

### 5.3 Why six registers are enough

The offline plan joins lists. The streaming plan summarises each list by the parts the query reads (this is what the compiler would do from `WHERE` and `RETURN`).

| list or step | what the query reads | kept |
|---|---|---|
| `b` (2 or more passes) | `b.first` (in `AFTER b.first`, `same_possession`, `RETURN`); the count only against 2 | first, count stopping at 2 |
| `p` (1 or more) | only "one is after `b.first`" | the latest one |
| `bp` | itself (event, `t`) | one entry in `pending` |
| `r` | itself | nothing |

`same_possession(b.first, bp)` becomes "clear the build-up registers when the holder changes". Events between `b.first` and `bp` are then in one possession (a possession is a stretch with no controlling event by the other team, 1.8).

### 5.4 Why one run is enough, not one per start (the dominance argument)

The obvious compilation is a non-deterministic automaton with one run per candidate start. For P01 that would make a run for every build-up pass, which is wasteful and unneeded. It can be replaced by the earliest start alone if three things hold, and they can be checked by the compiler from the query text:

1. **The selection prefers the earliest start.** 4.6: true first, then earliest start.
2. **Everything `WHERE` and the steps need from the start is monotone in it.** An earlier start makes "at least 2 build-up passes" and "a pressure after `b.first`" easier to satisfy, never harder.
3. **Nothing reads the later part of the list.** `WHERE` reads only `b.first`, and `RETURN` reads `b.first.t`.

Under these three, if any start makes a pair valid then the earliest one does, and the earliest is the one 4.6 would pick. So a start that is not the earliest can be forgotten. For three-valued data the same holds with two registers per list (earliest start that is certainly in the list, earliest that is possibly in it): the "possible" one stands in for the unknown truth value. This is written down but not checked by the code in section 8, which uses data with no unknown list members.

If a pattern fails the test (for example it counts `b` against a threshold above the minimum, or reads `b.last`), the compiler falls back to one run per start inside the current possession. The number of runs is then bounded by the number of candidate events in one possession.

### 5.5 Emission: per ending event, then per start event

Offline picks one match per ending event, then one per start event (4.6). Streaming does the same, in order.

**At each regain `r`** that passes the position test and the count test:
1. **Truth of the regain's conditions.** The count of our players ahead of the ball is a range (lowest, highest), computed from the frame at `r` (1.5, D-027). The lowest counts listed players past the ball. The highest adds the unseen players that could be past it (none if the area ahead of the ball is inside `seen`). `>= 3` is true if lowest >= 3, false if highest < 3, otherwise unknown. False: nothing to do.
2. **Per ending event.** Take the entry in `pending` with the earliest start, and among those the lowest `seq`. Its truth is the truth from step 1 (the other conditions are already definite in P01).
3. **Per start event.** Look at `reported[b_first]`.
   - Absent: report the match; store (truth, `r`).
   - Present as unknown and the new one is true: report an **upgrade** that replaces the earlier match; store the new one.
   - Otherwise: drop it.

So a second regain after a true match produces nothing, and an unknown match can be replaced only by a true one with the same start. This is the offline outcome (4.6, D-069).

**Three outputs.** `match` (first report), `upgrade` (an unknown becomes true), and **`settled`**, sent when the entry that produced a match leaves `pending`, i.e. when `W > bp.t + 8`. Until then an unknown match is provisional. A true match is final once reported. This is an addition to 4.7, which says only that an unknown may be replaced.

**The tie hold-back** (5.1) is what makes "reported at `W > r.t`" true. Without it a late event tied with `r` could change the order and with it the possession.

### 5.6 Other constructs: how they would compile (design only, not checked)

| construct | streaming mechanism | when it can be reported |
|---|---|---|
| event step | a state with a guard on the event; the guard reads registers as they were before the event | at the event |
| default order ("after every earlier step", 4.2) | free: events arrive in total order, so a step that arrives later is after every step already bound | at the event |
| `AFTER x` / `BEFORE y` | compare `seq` with a register for `x` | at the event |
| `X+`, `X{m,}` (D-033: every qualifying event) | list summary registers (5.3); the list ends when the next step's guard fires | when the next step arrives |
| last step repeated under `WITHIN POSSESSION` | keep the summary until the possession closes | at the close |
| `gameclock(a) - gameclock(b) <= d` | timer: the entry for `b` lives until `W > b.t + d` | at the event |
| `NOT EXISTS ... BETWEEN a AND b` (4.4, P20) | a register for the latest event of the negated type; the match waits until `W > b`, then checks it | when `W > b` |
| `STATE` intervals (4.5, 1.10) | run-length registers over frames: current definite and possible run start, with `BRIDGE` and `FOR` counters | when the interval closes |
| `FOR s IN {Left, Right}` | two copies of the registers | per copy |
| `players(R, t)` with `count`, `lowest`, `highest` | evaluated at the event on its frame, giving a range | at the event |

A pattern with a negation window and a closing possession is reported at the later of the two (4.7).

### 5.7 Frames

- **StatsBomb 360.** The frame is part of the event, so the count at `r` is computed when `r` is released. No buffer.
- **IDSSE and Metrica tracking.** The frame at `r.t` is the last frame at or before `r.t` (1.7). It has already passed when `r` arrives, so the matcher needs a ring buffer of recent frames. Its size is event lateness times 25 Hz. IDSSE events run about 0.45 s late (1.7), so about 12 frames, plus margin; 2 s (50 frames) would be a safe choice, a design figure that is not measured. All players are visible on tracking, so `unseen` is 0 and the count is definite.
- **IDSSE has no pressure events** (D-019, `loader_tracking.md`). Until pressure is derived from tracking, the `p` step is unknown and every P01 match on IDSSE is at best unknown. This is a data gap, not a streaming problem.
- **Unseen players** need `hidden_ahead`, the number of unseen players that could be past the ball. It is a polygon test on `visible_area` against the half-plane ahead of the ball. It is done once per frame, when the frame arrives, as in the offline design.

### 5.8 State and cost (design budget, not measured)

- **State per match:** six registers, plus `pending` and `reported`. `pending` holds at most the opponent's passes in 8 s, which is a handful. `reported` holds one entry per start still pending. Nothing grows with the length of the match.
- **Work per event:** a constant number of register updates and comparisons. The only heavy step is the frame count, once per regain.
- **Latency:** the matcher adds nothing of its own. The delay between a play and its report is set by the tie hold-back (until the next different `t`) and by the 8 s window for `settled`. On a 25 Hz feed the hold-back is 0.04 s. On an event-only feed it is the gap to the next event, which this document has not measured: the StatsBomb sample is not in this checkout (`data/` is git-ignored). Under `CLAUDE.md` "latency honesty": no percentiles are claimed; the hardware, the budget and the percentiles must be stated when this is built and run.

### 5.9 Revisions (Tier-2)

The causal Tier-1 feed gives definite reports as above. Tier-2 data (revised, identity-resolved) arrives later and can change events that were already used. A true match is never withdrawn inside one run; a revised feed is a *new run* over the revised data, and the two result sets can be diffed. This is a design stance, not something the semantics document says. It would need Kieran's agreement.

## 6. Variants, by hand

Each is the made-up match above with one change. All of them are also run by the check in section 8, and the streaming answer matches the interpreter in each.

| variant | what the matcher does | result |
|---|---|---|
| **Regain at 18.1 s** | at e5 the clock step drops e4 (`18.1 > 18`); `pending` is empty | nothing. Offline: 8.1 s, false |
| **Regain at 18.0 s** | e4 is kept (`18.0 > 18` is false); window holds | true, clip 0 to 23 s |
| **Only 2 players ahead** (x = 35, 36) | lowest 2, highest 2, `>= 3` false | nothing |
| **One build-up pass only** | `b_n` is 1 when e4 arrives, so e4 does not join `pending` | nothing |
| **No pressure** | `last_p` is none at e4, so e4 does not join | nothing |
| **Only 2 ahead and the view is a box around the ball** | lowest 2, highest 3 (one unseen player who could be ahead) | **unknown**, reported as `match` (provisional) |
| **Same, but the whole area ahead is visible** | the unseen player cannot be ahead: highest 2 | nothing |

The 18.0 s row is the boundary: 8.0 s is inside the window (1.7), and the machine and the interpreter agree on it.

### 6.1 A second regain after a true match

Add e6 at t = 16, our recovery, with the same frame as e5.

1. At e6: clock step keeps e4 (16 is not after 18). Our recovery is not a controlling event by the team that does not hold the ball (`holder` is already US), so no reset. It is a regain, the frame count is true, the pair is (e0, e4).
2. Per start: `reported[e0]` is (true, e5). Drop.

Nothing new is reported. The offline run picks the same pair for e6 at the per-end stage, then drops it at the per-start stage because the earlier ending wins. This is the result 4.6 asks for. **One thing to note for the team:** the start e1 with regain e6 would also be a valid match, but it never gets a chance because the per-end stage picks e0 for e6 first. That is what D-033 says. It is a consequence of doing the stages in this order, and it gives the same answer offline and streaming.

### 6.2 An unknown match replaced by a true one

e5 has the box view and two players ahead (x = 31, 32), so lowest 2, highest 3: unknown. Then e6 at t = 16 is a second recovery with a full view and four players ahead.

| at | action | output |
|---|---|---|
| e5 (t 15) | count is a range 2 to 3, so `>= 3` is unknown. Pair (e0, e4) is possible. `reported[e0]` absent | `match`, **unknown**, clip 0 to 20 s |
| e6 (t 16) | count is 4, true. Pair (e0, e4). `reported[e0]` is unknown and the new one is true | `upgrade`, **true**, ending at e6, clip 0 to 21 s |
| `W > 18` | e4 leaves `pending` | `settled` |

Offline: e5 gives (e0, e4, unknown), e6 gives (e0, e4, true), and the per-start stage keeps the true one: **one match, true, ending at e6, clip 0 to 21 s**. Streaming ends with the same single match. During 15 to 16 s a consumer has seen a match that was later replaced.

If e6 is at t = 19 instead (9 s after e4), e4 has gone. Nothing replaces the unknown, and `settled` arrives at `W > 18` with the unknown match standing. The check includes this case.

### 6.3 A regain after their possession closed

e5 (unknown, as above) closes their possession, because our recovery is a controlling event. `b_first` and `b_n` are cleared. e6 at t = 17 (true) still produces the upgrade, because `pending` still holds (e4, 10, e0), and that entry was made while the possession was open. A design that dropped `pending` at the possession change would miss this. The check includes this case.

## 7. On real data

The same two Euro 2020 matches as in the offline doc (StatsBomb open data: attribution required, non-commercial use). Coordinates are in metres from the centre spot, US attacking toward +x, times from the start of the half. **The event tables are copied by hand from the offline doc, not re-read from the StatsBomb files** (`data/` is empty in this checkout). Those tables list only the events that are part of the match. Other events happened in between and are not shown. The matcher would see them. They cannot change these results, for these reasons:

- an unlisted opponent build-up pass only raises `b_n`, which is already at 2;
- an unlisted pressure of ours only moves `last_p` later, which keeps it after `b_first`;
- an unlisted controlling event by us would reset the build-up registers. The offline doc found `same_possession(b.first, bp)` true, so there was none;
- an unlisted back-pass would add another entry to `pending`. Selection takes the lowest-numbered one for the earliest start, and the offline run chose the listed one.

The frames are stand-ins in the check: the listed players past the ball, the rest of our team behind it. The offline doc says six (example 1) and three (example 2) visible players settle the count, so unseen players cannot change it.

### 7.1 Example 1: an edge case (North Macedonia v Netherlands, match 3788770, Netherlands as US)

| after event (seq, time) | `holder` | `b_first` | `b_n` | `last_p` | `pending` | what happened |
|---|---|---|---|---|---|---|
| 493 (10:43.0, OPP pass) | OPP | 493 | 1 | none | empty | their possession (it may have started earlier, on events not listed). Starts at (43.0, -15.4), in the zone. Goes 6 m forward: not a back-pass |
| 496 (10:44.6, US pressure) | OPP | 493 | 1 | 496 | empty | not controlling |
| 497 (10:45.1, OPP pass) | OPP | 493 | 2 | 496 | empty | starts in the zone (x = 37.0, y = -32.6). A 31 m forward pass: not a back-pass |
| 498 (10:46.5, US pressure) | OPP | 493 | 2 | 498 | empty | |
| 501 (10:48.5, OPP pass) | OPP | 493 | 2 | 498 | (501, 10:48.5, 493) | 41 degrees from straight back: within 45. Before 501, `b_n` is 2 and `last_p` = 498 is after 493: it joins `pending`. It starts at x = 10.8, outside the zone, so it is not a build-up pass |
| 506 (10:55.3, US recovery) | US | none | 0 | 498 | (501, 10:48.5, 493) | see below |

**506.** The clock: 10:55.3 is not after 10:48.5 + 8 = 10:56.5, so 501 stays. The recovery is a controlling event by the team that does not hold the ball, so `holder` = US and the build-up registers are cleared. It is our regain. Position: x = 1.4 is in their half (`x >= 0`), true. The frame has six of our players past x = 1.4, so the count is 6 and `>= 3` is true. The window is 6.8 s (the 8 s limit is inside the timer). The pair is (493, 501), nothing in `reported`. **Reported: true, clip 10:41.0 to 11:00.3.**

The same as offline (true, clip 10:41.0 to 11:00.3). Notes:
- **The edge is the same edge.** The regain is 1.4 m inside their half and the streaming guard is the same test as the offline one. A tagging error of that size could still move it across the line.
- **When it is final.** After the clock passes 10:55.3, so at the next event with a later time (not in the table), or at the end of the half.
- **`settled`** arrives at 10:56.5, 4 s before the clip ends at 11:00.3. The match is true, so `settled` tells the consumer nothing new here.

### 7.2 Example 2: a regain well inside their half (Russia v Denmark, match 3788769, Russia as US)

| after event (seq, time) | `holder` | `b_first` | `b_n` | `last_p` | `pending` | what happened |
|---|---|---|---|---|---|---|
| 47 (1:31.4, OPP pass) | OPP | 47 | 1 | none | empty | in the zone; goes back toward our goal, not toward theirs |
| 49 (1:43.7, OPP pass) | OPP | 47 | 2 | none | empty | in the zone. 12 s after 47 and still the same possession |
| 52 (1:44.5, OPP pass) | OPP | 47 | 2 | none | empty | in the zone. 0.9 m forward: not a back-pass |
| 55 (1:45.4, OPP pass) | OPP | 47 | 2 | none | empty | in the zone. A long forward pass |
| 56 (1:47.4, US pressure) | OPP | 47 | 2 | 56 | empty | |
| 59 (1:47.9, OPP pass) | OPP | 47 | 2 | 56 | (59, 1:47.9, 47) | 44 degrees from straight back, just inside the 45 limit. `b_n` is 2 and `last_p` = 56 is after 47: joins `pending` |
| 63 (1:50.2, US recovery) | US | none | 0 | 56 | (59, 1:47.9, 47) | see below |

**63.** 1:50.2 is not after 1:47.9 + 8 = 1:55.9, so 59 stays. The recovery resets the build-up registers. Position: x = 11.2, true. Three of our players are clearly past it (x = 16.5, 20.0, 27.9): count 3, `>= 3` true. Window: 2.3 s. The pair is (47, 59). **Reported: true, clip 1:29.4 to 1:55.2.**

The same as offline. Notes:
- **The first build-up pass is 12 s before the second.** `b_first` stays 47 for the whole stretch: only a change of holder would clear it, and none happened. A rule that expired build-up passes after some seconds would lose this match; the semantics has none.
- **44 degrees.** The guard is the same test as offline. Pass locations in StatsBomb are tagged by hand, so a 1 degree error would remove this match, as in the offline doc.
- **`settled`** arrives at 1:55.9, after the clip ends at 1:55.2.

### 7.3 What the real data adds, and does not

- Both matches give the same answer streaming and offline, and the check in section 8 runs both (the interpreter and the streaming machine agree on truth, start, ending event and clip).
- Neither example has a second regain, an unknown count or a tied timestamp, so the cases in section 6 are not seen on real data. Ten matches are true across all 51 Euro 2020 matches with 360 data (offline doc); only these two have been traced, and the 4 unknown ones have not.
- Not measured: how long the hold-back delay is in real data. The tables show no event after the regain, and the sample is not in this checkout.

## 8. Check in code

`tests/test_press_trap_stream.py` holds a state machine for P01 only (the rules of 5.2 and 5.5, about 60 lines). It is not a compiler. It reads events one at a time and has no access to later ones.

- The variants in sections 4 and 6, and the two real matches in section 7 (each run), compared with `run_pattern` on truth, start event, ending event and clip. All agree.
- 1,500 random small matches (5 to 16 events: build-up passes, back-passes in and out of the zone, pressures, recoveries in and out of their half, our passes; times in half-second steps, so ties happen; random player counts ahead; the full view or a box). The final streaming answer equals the interpreter's on all 1,500. Most of the random matches have no match at all (33 have one: 29 true and 4 unknown), so this is a regression check on the control logic and not a measure of coverage.
- The zone and pass-angle tests are written again in the test file, not imported, so a mistake in either shows up as a disagreement. The player-count range uses rectangular visible areas only.
- **Tie hold-back.** The hold-back of 5.1 is written in the test file (a group of events with the same `t` waits for a later one, then is released in `seq` order). Two tests:
  - A hand case: a pressure and the back-pass share t = 10, the pressure first in the order. If the back-pass arrives first and nothing holds it back, the back-pass is judged before the pressure is known and the match is lost. With the hold-back the interpreter's answer is returned.
  - 1,500 random matches with many ties (times in whole seconds), each tie group delivered in a random order. Without the hold-back the answer differs from the interpreter in 17 of them; with it, in none. Only 28 of the 1,500 have a match, so this is a small sample of cases where it matters.
  - Only ties are shuffled. A tied event cannot arrive after the clock has passed its `t`; later lateness is not tested. Nothing is measured about how the delay costs time.
- What it does not cover: tracking sources and the frame buffer, unknown members in a list, more than one period, and the second half's mirrored orientation.

## 9. Notes for the write-up, and what needs the team

`docs/semantics.md` is frozen. Nothing below changes what a query means, so none of it is an edit to that file. These are recorded here. Any change to `semantics.md` after the freeze would be a team decision.

**Known wording issue in 4.7 (not changed).** 4.7's last bullet says the order inside a tie can change what a window holds. 1.7 rule 2 says windows use the clock only, so tie order cannot flip a window (P01's 8 s window is not affected). What a tie can change is sequencing (`AFTER`, `BEFORE`, the default order) and possession. The tie tests in section 8 show a lost match from exactly that. Results are the same under both readings. Only the sentence is wrong.

**Implementation notes (streaming design, not language):**
1. **Reporting after ties.** 4.7 already says an event is not final until the clock passes its `t`. Section 5.5 reports at release, after the clock has passed, through the tie hold-back (5.1).
2. **`settled` and provisional unknowns.** An unknown match can be replaced for up to the window (8 s after the back-pass here), as 4.7 and D-069 already allow. `settled` is a message a matcher can send when the window has closed. It is a protocol choice and does not change what a match is.
3. **Dominance (5.4).** A compiler optimisation with three conditions the compiler can check. It relies on 4.6, which is already written.
4. **Clip end after the report.** `RETURN clip(..., r.t + 5s)` ends after the match is reported. A consumer that wants video has to wait. This is how a clip is used, not what it means.
5. **Tier-2 revisions (5.9).** A design stance: a revised feed is a new run. For Kieran to confirm.
6. **Offline plan.** The offline walkthrough keeps combination B and discards it. 5.4 says why streaming need not build it. The offline compilation design could use the same trick (keep only the earliest start for each back-pass), which that document notes as possible "only after `WHERE` is known to hold for that start". The condition here is stronger and checkable: `WHERE` does not read the start.

## Comparison with FlinkCEP

`baselines/P01_flinkcep.java` (not compiled, written by hand) is a streaming pattern too. It cannot say the three things this design depends on: that presses may overlap the build-up, that the 8 s window is measured from `bp`, not from the whole match, and (not in that sketch) the two-stage choice of one match per end and per start. Those would have to live in a process function after the pattern, which is the part of the design in 5.5 that FlinkCEP does not give.
