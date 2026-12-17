# PitchQL semantics (working draft)

Plain-English rules first, symbols later. One decision per entry: what, why (and which corpus pattern forced it), what was rejected.

**How to read the status labels.** Text from the team's earlier commits (1.1-1.3 as written, 1.6) stands as written. Anything marked **[PROPOSED by Kieran, to be approved]** is Kieran's working proposal and is not agreed with Zesan and Bashir. This covers 1.4, 1.7, the proposed edits inside 1.1-1.3, and decisions D-001 to D-022 in the decision log. Edits made after Kieran's review of D-001 to D-034 are marked **[PROPOSED review edit]**. **Freeze:** every decision in the log (D-001 onward) now ends with "Confirmed by freeze." From the freeze, all of them are settled, and the older "proposed", "to be approved" and "team not yet confirmed" wording in each Status line and in the section text is history, not a current state.

## Open questions

- [~] Total order over events with equal or duplicate timestamps: sequencing uses (period, t, seq), windows use the clock only (see 1.7). [PROPOSED by Kieran, to be approved; provisional]
- [~] Which 25 Hz tracking source: both IDSSE and Metrica, plus StatsBomb for events and 360 (see D-001). [PROPOSED review edit, to be approved]
- [~] What counts as one possession, and do patterns reset when it changes: defined from controlling events; no reset by default, scoping is opt-in (see 1.8). [PROPOSED, to be approved]
- [~] Which clock do time windows use: game clock (see 1.7). [PROPOSED by Kieran, to be approved]
- [~] Negation over intervals and repetition: negation is asked over a window; repetition takes every qualifying event (see 4.2, 4.4). [PROPOSED by Kieran, to be approved]
- [~] Players outside the 360 `visible_area`: try every placement of the unseen players (see 1.5). [PROPOSED, to be approved] Reviewer asks about lower and upper bounds: see `docs/feedback.md` item 1
- [~] Press-trap: "ahead of the ball" is measured at the regain (see `queries/P01.pql`). [PROPOSED by Kieran, confirmed by Kevin; team not yet confirmed]
- [~] Press-trap: "regain" is a recovery, interception or won tackle; no established control needed (see `queries/P01.pql`). [PROPOSED by Kieran, to be approved]

## 1. Data model

### 1.1 Match

A **match** is the unit a query runs over. It bundles everything recorded about one game: who played, when each period started and ended, and the data streams.

```
Match = {
  id        : MatchId
  source    : statsbomb | idsse | metrica
  home, away: Team                      -- see 1.2
  periods   : [Period]                  -- in order
  events    : [Event]                   -- see 1.4; totally ordered (section 4)
  frames360 : Event -> Frame?           -- StatsBomb 360 only; at most one per event
  tracking  : [Frame]?                  -- IDSSE or Metrica; 25 Hz
  pitch     : { L : Distance, W : Distance }   -- length and width in metres, see 1.6
  meta      : { date?, competition?, season?, stadium?, ... }   -- not queryable
}

Period = { n : 1..4, start : Instant, end : Instant }
```

Where each field comes from:

| field | StatsBomb | IDSSE | Metrica |
|---|---|---|---|
| `id` | `match_id` | `MatchId` (e.g. `DFL-MAT-J03WMX`) | sample game number (1, 2, 3), prefixed `metrica-` |
| `home`, `away` | `home_team`, `away_team` (id and name) | match info `HomeTeamId` / `GuestTeamId` and names | `Home`, `Away` (no names, anonymised) |
| `periods` | `Half Start` / `Half End` events per `period` | start from the `KickOff` event of each `GameSection` (1.7); end from the last tracked frame of the period (to verify) | first and last frame of each `Period` value in the tracking file |
| `events` | events file, ordered by `index` | events file, sorted by time then `EventId` (1.7), `Delete` events applied | Metrica event file, if present (to verify once `data/` is restored) |
| `frames360` | 360 file, joined on `event_uuid` = event `id`; empty if the match has no 360 data | none | none |
| `tracking` | none | positions file, joined on frame number `N` | tracking files (home and away), joined on frame number |
| `pitch` | not given: assume 105 x 68 | match info `PitchX`, `PitchY` | not given: assume 105 x 68 (sample README) |
| `meta` | `match_date`, `competition`, `season`, `stadium`, ... | `MatchDay`, `Season`, `Host`, `PlannedKickoffTime`, pitch size (`PitchX`, `PitchY`) | none (anonymised) |

**One query, one match (decided).** A query is evaluated on one match at a time. Running it on a set of matches returns the union of the per-match results, each tagged with its match id. No pattern variable can bind to things from two different matches.
- Why: every corpus pattern happens inside one game (P01 is written `ON match M`). Possession, the game clock and "us" only make sense inside a match.
- Rejected: cross-match queries ("the same press in two matches in a row"). No corpus pattern needs them, and they belong to precedent retrieval (Project 4).

**"Us" is a parameter of the run, not of the match (decided).** A query names roles `US` and `OPP`. A run binds `US` to one of the two teams. Running a query on a match means running it twice, once per binding, unless the analyst fixes `US` (e.g. `US = home`). Every result records which team was `US`.
- Why: almost every pattern is written from one side ("our press", "we regain": P01, P02, P23). Coordinates already depend on this choice (1.6: +x is toward the goal `US` attacks).
- Rejected: fixing `US = home`. That would miss half the counterpresses in the StatsBomb flag experiment (P02).

**Periods 1-4 only (decided).** Periods 1 and 2 are the halves, 3 and 4 are extra time. Period 5 (penalty shootout) is dropped when loading.
- Why: a shootout has no open play, no possession in the usual sense, and no corpus pattern refers to it.
- Rejected: keeping it as an ordinary period. Shot-based patterns such as P20 (shot assist) could then match shootout kicks.

**No pattern spans a period boundary (decided).** Each pattern match lies inside one period.
- Why: the ball is out of play at half time, StatsBomb's `possession` restarts, and the teams swap ends. A press that "carries over" a half-time break means nothing.
- Rejected: allowing windows across periods. Time windows over a gap of 15 minutes would be well defined on a wall clock but tactically meaningless.

**Score is derived, not stored (decided).** The final score fields (`home_score`, `away_score`) are not part of the match. Instead, `score(team, t)` is computed from goal events up to instant `t` (goals from shots with outcome `Goal`, plus `Own Goal For` events).
- Why: P21 ("dropping into a block when leading late") needs the score *at a moment*, not at the end.
- Rejected: the final score as a match attribute. It would leak the future into a streaming run.

**StatsBomb and Metrica are never joined (fact, not a choice).** They never cover the same game. A pattern that needs both events and tracking (P04, P18, P21) can only run on a Metrica match with its own events.

**[PROPOSED by Kieran, to be approved] Edits to 1.1 now that IDSSE and Metrica are both used (D-001, D-002 to D-007):**
- `Match.source` is `statsbomb | idsse | metrica` (applied in the record above), and `tracking` comes from IDSSE or Metrica. The table above now has an IDSSE column [PROPOSED review edit]; IDSSE fields are also given in 1.5, 1.6 and 1.7.
- The "never joined" rule becomes: events and tracking join only within one source and one match. IDSSE ships its own synced events, and Metrica has its own event file (to verify), so P04, P18 and P21 run on either with its own events. StatsBomb is never mixed with tracking (D-007). [PROPOSED review edit]
- IDSSE events lack Pressure, Carry, Ball Receipt and Dribble events, so those are derived from tracking on IDSSE (D-019).
- Dead-ball stops inside a period do not break a pattern; only a period boundary does (D-005).
- The other 1.1 choices (one match, `US` run both ways, periods 1-4, derived score) are kept as written (D-002, D-003, D-004, D-006).

### 1.2 Team

A **team** is one of the two sides in a match. It only has meaning inside its match: since a query runs on one match (1.1), nothing about a team carries over to another match.

```
Team = {
  id   : TeamId
  name : string?                -- none for Metrica (anonymised)
  side : home | away
}

Role = US | OPP
team : Role -> Team             -- fixed by the run (1.1); team(OPP) is the other team
```

Where each field comes from:

| field | StatsBomb | Metrica |
|---|---|---|
| `id` | `home_team_id` / `away_team_id` in the match file; `team.id` on events | `Home`, `Away` (the `Team` column and the tracking file names) |
| `name` | `home_team_name` / `away_team_name` | none |
| `side` | which of `home_team` / `away_team` it is | `Home` or `Away` |

**Queries name roles, never teams (decided).** The language has no team literals. A condition such as `team = US` compares an event's team with whatever team the run bound to `US`. To look at one club, the analyst fixes the binding when running the query (e.g. `US = home`); the query does not change.
- Why: every corpus pattern is written from a point of view ("our press", "their half"), never about a named club. A query that names "Italy" can't be reused on another match.
- Rejected: team names or ids as literals. They tie a query to one dataset, and Metrica has no names at all.

**Exactly two teams; officials and the ball are not teams (decided).** Each player belongs to exactly one of the two teams for the whole match. Referees (present in some tracking feeds) are dropped when loading. The ball is its own object, not a member of either team (see 1.5).
- Why: `US`/`OPP` and the mirroring rule in 1.6 both need every player to be on exactly one side.
- Rejected: a third "neutral" team for officials. No corpus pattern refers to them.

**No declared formation (proposed).** StatsBomb records the formation each team says it plays (`Starting XI` and `Tactical Shift` events, e.g. 4-2-3-1). It is not part of `Team` and cannot be queried.
- Why: the shape patterns (P05 low block, P08-P09 rest defence, P22 horizontal compactness) describe where players actually stand, not the label on the team sheet. They must be computed from positions (1.5), and Metrica has no formation data anyway.
- Rejected: `formation` as a team attribute. Queries could then match the provider's label instead of the shape, and would not run on Metrica.

**Team metadata is not queryable (decided).** Managers, country, gender and group (StatsBomb) go into `Match.meta` with the rest of the descriptive fields.
- Why: no corpus pattern uses them.

**Team-level measures are functions, not fields.** Quantities such as a team's width, the height of its back line, or its compactness change from frame to frame, so they are not stored on `Team`. They are defined later as functions of a team's player positions at an instant (1.5 and section 2).

**Which team has the ball is not a team attribute.** StatsBomb's `possession_team` is a property of an event and of a possession, and is covered with possession (open question above).

### 1.3 Player

A **player** is one person on one of the two teams. Like a team, a player only has meaning inside its match.

```
Player = {
  id   : PlayerId
  team : Team                       -- fixed for the whole match (1.2)
}

keeper   : Player x Instant -> bool         -- is the player in goal at t
on_pitch : Player x Instant -> bool         -- is the player on the pitch at t
players  : Role x Instant -> PlayerSet      -- the team's players on the pitch at t
```

Where each part comes from:

| part | StatsBomb | Metrica |
|---|---|---|
| `id` | `player.id` | tracking column name (`Player1` ... `Player28`), prefixed `metrica-` |
| `team` | team of the `Starting XI` or `Substitution` event that brings the player on | which tracking file (home or away) the column is in |
| `keeper` | position `Goalkeeper` in `Starting XI`, `Tactical Shift` and `Substitution` events | not given; must be inferred (to verify on the sample) |
| `on_pitch` | from `Starting XI`, `Substitution`, `Player Off` / `Player On`, and red cards | position is not `NaN` in the tracking file |
| name, shirt number | `player.name`, `jersey_number` (into `meta`) | shirt number from the tracking header (into `meta`) |

**Queries name no players (decided).** As with teams (1.2), the language has no player literals. Patterns talk about players through what they do or where they are ("the passer", "players ahead of the ball"), never by name. Names and shirt numbers go into `meta`.
- Why: no corpus pattern names a player, and Metrica players are anonymised.
- Rejected: player names or ids in queries. To look at one player, the analyst filters the results.

**360 freeze frames do not identify players (fact, not a choice).** A 360 frame lists positions with three flags: `teammate` (same team as the event's actor), `actor` (the player doing the event) and `keeper`. There is no player id. So in a 360 frame, a query can count and quantify over positions ("at least three of our players ahead of the ball", P01), but cannot ask which player stands where, or follow a player from one frame to the next. Only the actor is linked to a `Player`, through the event. The `teammate` flag is turned into `US` / `OPP` when loading, using the actor's team. (Frame contents are defined in 1.5.)

**The only declared position is goalkeeper (decided).** `keeper(p, t)` is part of the data model. Other positions (full-back, centre-back, winger) are not: they are worked out from where players stand, like the shape patterns in 1.2.
- Why: several patterns need keeper vs outfield players (P23 "outfield players", P30 "second-last defender", which counts the keeper). It is the one position all sources can give: StatsBomb events and the 360 `keeper` flag have it directly, and Metrica can infer it. Patterns that name other positions (P04 and P31 "full-back") mean where the player is, not the label.
- Rejected: StatsBomb's `position.name` (about 25 values) as the *only* meaning of "full-back". 360 frames and Metrica don't have it, and it would make "full-back" mean the team-sheet label. This follows the same reasoning as "No declared formation" in 1.2.
- **[PROPOSED review edit] Optional `role_label`.** Where a source records a player's position group (StatsBomb events, IDSSE `PlayingPosition`), it is kept as an optional field next to the coordinate-based definition, and is unknown where the source has none (360 frames, Metrica). Coaching sentences say "right-back" about the role, so P04 and P31 need both readings. This also protects the 90% exit criterion if the coordinate definition turns out hard to write.

**Who is on the pitch changes over time (decided).** `players(R, t)` is the set of players of team `R` on the pitch at instant `t`. It returns `Player` values (id and team), not a count and not positions: `count(players(R, t))` gives the number, and where a player stands comes from a frame (1.5). Substitutions, temporary exits (`Player Off` / `Player On`, e.g. injury treatment) and red cards change it.
- Why: counts such as P01's "at least three players ahead of the ball" must not include substitutes or sent-off players.
- Rejected: a fixed set of eleven per team. It would be wrong after every red card.

**Lineup changes take effect at their place in the event order (proposed).** A substitution, temporary exit or red card changes `players(R, ·)` from the next event in the total order (section 4), not from its timestamp. So if a `Substitution` and a pass share a timestamp, the substitute is on the pitch for the pass only if the pass comes after the substitution in StatsBomb's `index` order. A tracking frame sees every change from events at an earlier or equal time.
- **[PROPOSED review edit] Two clocks for who is on the pitch: the event's place in the order, and the frame's time.** An event evaluating `players(R, ·)` uses its own place in the order, even though it reads positions from the frame it sees (1.7). That frame is the last one at or before the event's `t`, and by the rule above it already includes any substitution tied at that `t`, whatever its place in the order. So the two can differ on a tie. The event wins: the set of players on the pitch is the one from the order, and the frame only supplies positions.
  - A player listed in the frame but not on the pitch at the event's place in the order (a substitute tied after the pass) is ignored.
  - A player on the pitch at the event's place in the order but not yet in the frame (a substitute tied before the pass, or between two frames) is counted with `loc` unknown, as in 1.5. This keeps `unseen` from going negative.
  - A state condition with no event (a run over frames, 1.10) has no place in the order, so for frame `k` it uses the frame's time: every change from events with `t <= t_k`.
  - A 360 frame belongs to its own event, so the two always agree.
- Why: two events can share a timestamp, and the answer must not depend on how ties happen to be broken. In practice substitutions happen while the ball is out of play, so such ties should be rare.
- Depends on: the total-order rule (open question above).
- **[PROPOSED by Kieran, to be approved]** Adopted as written (D-016). The total-order rule it depends on is now proposed in 1.7 as (`period`, `t`, `seq`). The last sentence ("a tracking frame sees every change from events at an earlier or equal time") is now backed by the event-to-frame rule in 1.7: frame `k` sees every event with `t <= t_k`.

**Metrica: on the pitch from first to last tracked frame (proposed).** A Metrica player is on the pitch from their first non-`NaN` frame to their last non-`NaN` frame in each period. A `NaN` inside that span means the player is on the pitch but their position is unknown, so conditions on that player's position evaluate to unknown, as for a player outside the 360 visible area. If the Metrica event file has substitution events, they are used instead (to verify).
- Why: a `NaN` can mean "substituted off" or "not tracked for a moment", and the two must not be confused. A substituted player cannot come back on, so a player's span has no real gaps from substitutions.
- Known limit: a temporary exit (e.g. injury treatment) also shows as a `NaN` gap, so the player counts as on the pitch with an unknown position while actually off. This can turn a definite answer into unknown, but never into a wrong true or false.
- Rejected: treating every `NaN` frame as off the pitch. A short tracking dropout would then remove a player from counts such as P01's.
- **[PROPOSED by Kieran, to be approved]** Kept, and used for Metrica matches now that both tracking sources are used [PROPOSED review edit]. For IDSSE matches (D-001), starters come from the match info (`Starting="true"`) and changes from substitution events (D-017). IDSSE marks starting keepers with `PlayingPosition="TW"`; a substitute keeper must be inferred from substitution events (D-014). The reason "Metrica players are anonymised" for "queries name no players" is weaker with IDSSE, but the rule stands because patterns are not player-specific (D-013). Also: IDSSE tracking has player ids, so following a player between frames is possible there; only 360 frames lack ids.

### 1.4 Event **[PROPOSED by Kieran, to be approved]**

An **event** is one recorded thing in the match data (a pass, a tackle, a shot). It is an input that query conditions look at, not what a query returns.

**One shared shape (D-018).** Every source's events are converted into the same shape, so `type = Pass` means the same on StatsBomb and IDSSE. Source-specific detail is kept as optional extra fields.

**One list of types (D-019).** Pass, cross, shot, tackle or duel, recovery, foul, set piece, substitution, card, goal, pressure, carry, receipt, dribble, miscontrol, interception, block, dribbled past, clearance, goalkeeper action (save or catch). The three after `miscontrol` were added for P02; the last two [PROPOSED review edit] are needed by 1.8, because a clearance or a keeper save is a deliberate touch that decides who holds the ball. An interception that wins the ball also counts as a recovery (1.8). Each type has one definition. A source either records a type or derives it from tracking. If a source cannot supply a type, conditions on it are unknown, not false.

**Stored fields (D-020):** `id`, `type`, `subtype`, `team` (`US` / `OPP`), `player`, time (`period`, `t`, `seq`, see 1.7), `location` (canonical, see 1.6), `outcome`, `end_location`, `recipient`, `restart` (open play, or corner, free kick, throw-in, goal kick, kick-off, penalty). Checked against corpus v0.3.0: end location (P03, P07, P12, P27), recipient (P18, P31; P12 reads the target from `end_location`, because StatsBomb omits the recipient on 25 of 178 incomplete passes in match 3795506), restart (P02, P06, P13, P32). Rule of thumb for P18 and P31 (not decided; queries not written yet): keep `recipient` where a later step uses that player's identity, and use `end_location` where only the landing spot matters. P18 only uses completed passes, which all had a recipient in that match, but IDSSE has to be checked, and the next toucher is a fallback. P31 is about passes that often fail, so a location rule (a pressure by us near `end_location` that starts before the ball arrives) may be needed for the passes with no recipient.

**Derived, not stored (D-021):** turnover, touch count and under-pressure are named definitions written in section 3; what each means is decided there.

**Missing values (D-022):** a field is a value, **none** (does not apply, so a condition is false) or **unknown** (source should have it, so a condition is unknown).

**Source loading notes:** IDSSE events include 108 `Delete` events that retract earlier events; apply them at load (D-007). IDSSE goals come from `ShotAtGoal/SuccessfulShot` (own goals still to check) (D-006).

### 1.5 Frame **[confirmed by Kevin, including the items tagged proposed below; team not yet confirmed]**

A **frame** is a snapshot of where the players and the ball are at one instant. There are two kinds: a **360 freeze frame** (StatsBomb: one per event, shows only part of the pitch) and a **tracking frame** (IDSSE or Metrica: 25 Hz, whole pitch). Both have one shape, so a condition such as "three of our players ahead of the ball" (P01) is written once and runs on either.

```
Frame = {
  kind    : freeze | tracking
  time    : Instant                  -- (period, t), see 1.7
  ball    : Location | unknown
  seen    : Region                   -- where players are listed: the 360 visible_area, or the whole pitch
  players : [PlayerPos]              -- only players inside `seen`
}

PlayerPos = {
  team   : US | OPP
  loc    : Location | unknown        -- canonical coordinates (1.6)
  player : Player | none             -- tracking: the player; 360: none, except the actor (1.3)
  actor  : bool                      -- 360 only
  keeper : bool
}
```

Where each part comes from:

| part | StatsBomb 360 | Tracking (IDSSE, Metrica) |
|---|---|---|
| `kind` | `freeze` | `tracking` |
| `time` | inherits its event's time (1.7) | frame time, one frame every 0.04 s (1.7) |
| `ball` | the event's `location` (the freeze frame has no ball entry; to verify) | ball position in the frame; Metrica can be `NaN` |
| `seen` | `visible_area` polygon | whole pitch |
| `players` | `freeze_frame` positions | every player on the pitch (1.3); Metrica players with `NaN` are listed with `loc` unknown |
| `team` | `teammate` flag, read against the actor's team (1.3) | which team the tracking column belongs to |
| `player` | none, except the actor, via the event (1.3) | player id (IDSSE) or column name (Metrica) |
| `keeper` | `keeper` flag | `keeper(p, t)` from 1.3 |

Not every event has a 360 frame (to verify on the sample), so `frames360` (1.1) can be empty for an event.

**A frame is one instant (proposed).** It stores positions only. Anything over time (a velocity, a line-breaking run, compactness collapsing) is built from a sequence of frames, with interval meaning given in sections 2 and 4.
- Why: the program document asks for interval-valued state, and tracking frames already form the sequence. Storing intervals inside a frame would duplicate that.
- Rejected: velocity or run intervals as stored frame fields.

**A frame lists only what the source saw, and `seen` says where (proposed).** A player missing from a 360 frame may be off the visible area, not off the pitch. Tracking frames have `seen` = the whole pitch. The frame itself does not decide true, false or unknown; the rule below does.
- Why: without `seen`, a missing player and an unseen player look the same.

**Unseen players: try every placement (proposed).** For each team, the **unseen** players are the players on the pitch at the frame's time (`players(R, t)`, 1.3) minus the players listed in the frame. Each unseen player is somewhere on the pitch, outside `seen`. A **completion** of the frame is one choice of a point for every unseen player. A condition that looks at positions is then:
- **true** if it holds in every completion (definite),
- **false** if it holds in no completion (discarded),
- **unknown** otherwise (possible).

Conditions combine with three-valued AND, OR and NOT. A pattern match is true if all its conditions are true, false if any is false, and unknown otherwise. The analyst may discard the unknown (possible) matches.

How it is computed: the interpreter does not list completions. For a count over a region R, the lowest value is the listed players inside R, and the highest is that number plus the unseen players who could be in R. That is none if R lies inside `seen`, and at most the number of unseen players otherwise. "At least k" is true if the lowest value is at least k, false if the highest is below k, and unknown in between. Order measures such as "the last defender" (P30) are handled the same way, as a range of positions.

Worked case (P01, "at least 3 of our players ahead of the ball"): 11 of our players on the pitch, 8 listed, so 3 unseen; 2 listed players are ahead of the ball.
- If the area ahead of the ball reaches outside `seen`, the count is 2 to 5, so the condition is unknown.
- If the whole area ahead of the ball is inside `seen`, the unseen players cannot be there, the count is 2, and the condition is false.

Other cases:
- **No 360 frame for the event:** `seen` is empty, so every position condition is unknown.
- **Tracking frames:** `seen` is the whole pitch, so there are no unseen players. A listed player with `loc` unknown (a `NaN`) can be anywhere on the pitch, which gives the same rule as the "unknown" in 1.3 and D-022.
- **Event fields** are never affected by the visible area.

- Why: it gives a definite false when the data allows one (the unseen players cannot be in the area asked about), and unknown only when the data really cannot tell. This matches the true / unknown / false meaning in the project idea.
- Cost: three-valued AND ignores that one unseen player can appear in two conditions, so it can give unknown where the exact answer is definite. The three-valued combining itself never turns such a case into a wrong true or false, but two things below can.
- **Assumption, not verified:** the 360 list is complete inside the visible area, so a player missing from the list is outside it. If a missing player is inside it, an answer can be wrong. It cannot be checked without tracking for the same match. The polygon is also not exact: 746 of 55,037 listed positions lie outside their own polygon (`docs/loader_statsbomb.md`).
- **The reference interpreter approximates:** it tries unseen players only at points 1 m apart. It can miss an off-camera strip thinner than 1 m, and then give true or false where the rule says unknown.
- Rejected: "unknown whenever the region touches outside `seen`" (simpler, but never gives a definite false for a count); guessing where unseen players probably are (for example "deep defenders are usually unseen", P08, P09), which would put a guess inside a definite answer.

**Speed and acceleration are computed from positions (proposed).** The language's `speed` comes from the distance between frames over time, so it means the same on IDSSE and Metrica. IDSSE's own per-frame speed and acceleration are kept as optional extras, used only as a sanity check on our arithmetic. They are computed by the provider from the same positions, so they are not independent evidence (D-001, D-025). [PROPOSED review edit] The length of the time step is set in section 2.
- Rejected: using the provider's speed in the language (only IDSSE has it, and there would be nothing independent to check against).

**Missing positions use "unknown" (proposed).** As in D-022, a player who is on the pitch but has no position in a tracking frame is listed with `loc` unknown, so a condition on that position is unknown. A player who is off the pitch is not listed.

**360 frames take their event's time, and their ball position when the actor has the ball (proposed).** A freeze frame has no time of its own (1.7), and no ball entry. When the event is one where the actor touches the ball (pass, cross, shot, carry, receipt, recovery, interception, dribble, miscontrol, clearance, goalkeeper action, set-piece restart), the ball is taken to be at the event's `location`. For any other type (pressure, block, foul, dribbled past, duel without possession) the ball is **unknown**, and conditions on it follow 1.5. [PROPOSED review edit]
- Consequence: P01's "ahead of the ball at the regain" on StatsBomb means ahead of where the regain was recorded. This is an approximation. A pressure's location is the presser, not the ball, so using it would put the ball in the wrong place.

Events line up with 25 Hz frames by the rule in 1.7.

### 1.6 Coordinates and pitch

Source systems:

| source | units | origin | direction |
|---|---|---|---|
| StatsBomb events and 360 | abstract 120 x 80 grid | corner | per team: each team's events are written as if it attacks toward x = 120 (checked: both goalkeepers sit at x of about 10 in every period) |
| IDSSE events | metres, 105 x 68 | corner | absolute (check against `KickOff` `TeamLeft`/`TeamRight` per period) |
| IDSSE tracking | metres, 105 x 68 | centre spot | absolute |
| Metrica events and tracking | normalised 0 to 1, pitch taken as 105 x 68 m (per the sample README, `docs/data_preview.md`) | top left, (0.5, 0.5) is the kick-off point | absolute; which team attacks +x in each period to verify on the sample |

**Canonical system (decided):** metres, origin at the centre spot, x from -L/2 to +L/2, y from -W/2 to +W/2, where `L` and `W` are the match's pitch length and width (`Match.pitch`, 1.1). For a 105 x 68 pitch that is x from -52.5 to +52.5 and y from -34 to +34. [PROPOSED review edit] Pitch size is read per match where the source gives it (IDSSE: `PitchX`, `PitchY`) and assumed to be 105 x 68 where it does not (StatsBomb, Metrica). The assumption is a known error source for metre distances on those two sources.

Conversions into canonical (before any direction handling):
- StatsBomb: `x_m = (x - 60) * L / 120`, `y_m = (40 - y) * W / 80` (y flipped, see below; `L` = 105, `W` = 68 assumed)
- IDSSE events: `x_m = x - L/2`, `y_m = y - W/2` (no flip, verified below; the sample match has 105 x 68)
- IDSSE tracking: none (no flip, verified below)
- **[PROPOSED review edit]** Metrica: `x_m = (x - 0.5) * L`, `y_m = (0.5 - y) * W` (y flipped because y runs down from the top; to verify). `L` = 105 and `W` = 68 are an assumption from the README, not a measurement. Every metre threshold on Metrica (for example speed in m/s) inherits it, so report it as a known error source.

**+y is the attacker's left (decided).** Reason: the number matches the word, so "on the left side" is `y > 0`. Rejected: StatsBomb's raw convention, where +y is the attacker's right.

**Attacking direction (decided):** every position is expressed relative to a reference team, with +x toward the goal that team attacks. Whichever team a pattern names as "us" (the subject team) is the reference team. This is about pitch orientation, not possession: our own goal is at -x and the opponent's goal at +x for the whole half, whoever has the ball. So "their half" is `x > 0`.
- StatsBomb events by the other team must be mirrored (x and y).
- IDSSE needs mirroring by period and team.
- `period` is kept as its own field on every event and frame, so half-based queries use it, not the sign of x.
- Rejected: storing the raw (source) pitch orientation. No corpus pattern needs it (the only half-related one, "before half-time", uses the clock). Add it later as an extra field if one does.

**IDSSE y direction (verified on match J03WMX):**
- Absolute direction: the team in `KickOff` `TeamLeft` attacks +x in that half (Bayern in the first half, Köln in the second). Teams swap ends at half time.
- Events: in the first half Bayern attacks +x, and its left-sided players (LV, OLM, IVL, DML) average y of 42-62 while its right-sided players (RV, ORM, IVR, DMR) average 9-31. So +y is already the attacker's left. In the second half the sides flip (e.g. RV Pavard goes from y 9 to 60), as expected when attacking -x.
- Tracking: Sommer's event positions (x - 52.5, y - 34) match his tracked X, Y within 1-3 m, with the same sign in both axes. So tracking and events share one orientation.
- Consequence: for IDSSE, mirror both x and y for the team attacking -x. For StatsBomb, mirror the other team's events (x and y).
### 1.7 Time **[PROPOSED by Kieran, to be approved]**

**Clock (decided): the game clock.** A time is a pair (`period`, `t`), where `t` is seconds since the start of that period. All time windows ("within 8 s") use it. A window cannot span two periods, so a pattern that would cross half-time never matches.
- **Why:** coaches refer to plays by the game clock; all three sources can be converted to it.
- **Includes dead-ball time:** the clock keeps running while the ball is out of play (e.g. a throw-in being taken).
- **Forced by:** P01 press-trap ("within eight seconds"), P02 counterpress (5 s).
- **Rejected:** wall clock (runs through half-time, injuries and VAR checks); ball-in-play clock (no source gives it directly). The latter can be added later as a named option.

How each source converts to (`period`, `t`):

| source | what it gives | conversion |
|---|---|---|
| StatsBomb | `timestamp` restarts at 0 each period; `minute`/`second` count from kick-off of the match | `t` = `timestamp` in seconds. Ignore `minute`/`second` |
| IDSSE events | wall-clock `EventTime` (+02:00) | `t` = `EventTime` minus the wall-clock time of that period's kick-off (`KickOff` event with the `GameSection`) |
| IDSSE tracking | wall-clock `T` (UTC), frame counter `N` | same as events, after converting to a common timezone |
| Metrica | `Time [s]` keeps counting across periods (period 2 starts at 2885.4 s) | `t` = `Time [s]` minus the time of the first frame of that period |

**To verify:** that the IDSSE kick-off event time and the first tracked frame agree closely enough to use as the period start (they may differ by a fraction of a second).

**Ordering and ties (decided for now, revisit after hand-checking tied cases in the viewer).** Two rules:
1. **Sequencing ("then") uses a total order** on (`period`, `t`, `seq`). `seq` is a tie-break number assigned by each source's loader, so events with equal `t` still have a definite order.
2. **Time windows use the clock only.** A 0 s gap counts as inside any window, whichever event comes first in the order. So an arbitrary tie order cannot flip a window or a negation ("no pressure in the 3 s before the pass").
   - **[PROPOSED review edit] Windows are measured by the clock difference, not by position in the order.** A "before" window of `d` seconds around an event at `t` holds the events with `t - d <= t_e <= t`, and an "after" window holds those with `t <= t_e <= t + d`. An event tied with the pass (same `t`) is in both windows, even when it comes later in the order. So "no pressure in the 3 s before the pass" fails if a pressure shares the pass's timestamp, whichever of the two has the lower `seq`.
   - **Order and window can disagree on a tie, on purpose.** A pressure tied with a pass but ordered after it is "after" the pass for `then`, and still "inside the 3 s before" window. This is the intended reading: a 0 s gap is below what the data can resolve, so the window errs toward counting the event.
   - **Which rule applies where:** `then` (sequencing) uses the order; `within d`, `before d`, `after d`, and `gameclock(x) - gameclock(y)` use only the clock; negation inside a window uses the window rule.
- **Why:** ties are common (43% of StatsBomb time slots in the sample match). Most are one real moment recorded as several events (receipt and carry, foul committed and foul won). Natural patterns such as "receipt, then pass" must still match. A 0 s gap is below what the data can resolve.
- **Forced by:** P01, P02 (windows); any pattern using `sequence`.
- **Rejected:** (1) treating tied events as simultaneous, with no order (breaks "receipt, then pass"); (2) one order for everything, windows included (window results would depend on the provider's arbitrary tie order).
- **Possible later refinement:** report a match as "unknown" when it only holds under one tie order. This would also cover the case above, where a tied event is inside a window but ordered on the other side.

How `seq` is assigned per source:

| source | `seq` |
|---|---|
| StatsBomb events | `index` (clean and gap-free). Fix the 3 timestamps that jump back by about 50 minutes at load |
| StatsBomb 360 | none of its own; inherits the time and order of its event (`event_uuid`) |
| Metrica events | row order in the file (rows are already sorted by period and start frame) |
| IDSSE events | sort by time first (file order is not time order: 199 neighbouring events go backwards, by up to 108 minutes), then by `EventId` |
| tracking frames | not needed (one frame every 0.04 s, no ties) |

**Data oddity to handle at load:** one Metrica event has an end frame before its start frame.

**Instant or interval (decided for now, revisit if hand-checking shows a boundary case).** Every event is an instant at its start time. The data model still stores `duration` / end time (StatsBomb `duration`, Metrica `End Time [s]`; IDSSE events have a single time, so end = start), but the language does not use it yet.
- **Why:** simplest option. A crude keyword check of the corpus found no pattern that needs an event's end (only P28, which is about tracking movement). Evidence it matters at the edges: in the sample match a pass lasts about 1.3 s typically (up to 7 s), a carry up to 26 s, a pressure about 0.8 s.
- **Consequence to know about:** "within 8 s of the first pass" in P01 is measured from the *start* of the pass. A regain at 8.6 s after the start of a 1.3 s pass does not match, though it is 7.3 s after the pass arrives. The author cannot write the other reading yet.
- **Rejected:** everything an interval (every window must name an end; heavier); hybrid with an optional `end` and `during` (not needed yet).
- **Extension path:** add `end` and `during` later. Adding them does not change any existing pattern, because the default stays "start time". Do this before the freeze date.
- **Not affected:** tracking state is interval-valued regardless (required by the program document); that is separate from event durations.

**Event-to-frame alignment (decided for now, pending two IDSSE checks below).** Tracking state is interval-valued: frame `k` at time `t_k` holds over `[t_k, t_k + 0.04 s)`. An event at time `t` sees the last frame at or before `t`, the frame whose interval contains `t`. An event exactly on a frame time sees that frame. Conversely, frame `k` sees every event with `t <= t_k`.
- **Why:** it never uses a future frame. Tier-1 live feeds have none, so offline and live runs give the same answer for the same pattern.
- **Cost:** the frame can be up to 0.04 s stale (about 0.3 m for a sprinting player), below the timing noise of the event data.
- **StatsBomb 360:** no alignment needed. A freeze frame belongs to its own event (`event_uuid`).
- **Rejected:** nearest frame (can pick a future frame, so live and offline can disagree); interpolating between frames (precision the data does not have; heavier semantics).
- **IDSSE check 2 (kick-off vs first frame), done on the sample:** the kick-off event is at 13:30:12.230 UTC and the first tracked frame (`N=10000`) is at 13:30:12.600, so the first frame is 0.37 s *after* the kick-off. Frame times are on a 0.04 s grid, but not one anchored to the kick-off. Take the period start from the kick-off event, so frame `t` values are 0.37 + 0.04k. Events before the first frame (the kick-off pass itself) see no frame, so conditions on tracking at them are unknown.
- **Source timing quality (data issue, not part of the language).** Compared on the same test (event position vs ball position by frame offset, passes and shots/plays only):

  | source | best offset | median gap at best offset | median gap, no shift |
  |---|---|---|---|
  | Metrica (823 events, sample game 1) | 0.00 s | 0.35 m | 0.35 m |
  | IDSSE (903 events, J03WMX) | about 0.45 s early (0.44 s first half, 0.48 s second) | 4.1 to 4.5 m | 4.9 to 5.2 m |

  Metrica events carry tracking frame numbers, so they line up by construction. IDSSE event times are late and noisy (likely hand-tagged). The language does not correct for this: it assumes each source's times are right. Each loader may take an optional `event_time_offset` (seconds, default 0), kept outside the language. **[PROPOSED review edit, replaces "evaluation runs use 0"]** The offset is fitted once per source from tracking against events (never from StatsBomb labels), fixed before any evaluation, and applied to every run. The independence rule is about reference labels, and this fit uses neither them nor any pattern result. Report results with the fitted offset and with 0. An error of 4 m or more matters for patterns that read tracking at an event's time (e.g. P01). Metrica stays as a second source, with clean timing.

### 1.8 Possession **[PROPOSED, to be approved]**

A **possession** is a stretch of play in which one team has the ball. It lies inside one period (D-005).

```
Possession = { team : Role, period : 1..4, start : Instant, end : Instant }
possession : Event -> Possession      -- the possession the event falls in (events of either team)
```

**The language defines possession itself (proposed).** A *controlling event* is a pass, cross, shot, carry, set-piece restart, clearance, goalkeeper save or catch, or recovery (this includes an interception or a won tackle). [PROPOSED review edit: clearance and goalkeeper action added] Every source records these or can derive them (D-019). Then:
- A possession for team T starts at the first controlling event by T after the other team held the ball, or at the first controlling event of a period (the kick-off).
- It continues through any events, of either team, that are not controlling (a pressure, a lost duel, a foul committed).
- It ends just before the other team's next controlling event, or at the end of the period. In interval terms (1.10) it is `[start, end)`, with `end` the time of that next controlling event.
- **[PROPOSED review edit] A possession is open until it ends.** Which possession an event falls in is known at that event, because the start is already known. The `end` is known only when the other team's next controlling event arrives (or the period ends), so a causal live feed (Tier-1, no future) cannot know it earlier. Until then the possession is *open* and its `end` is unknown. Rules that need only the start or the holder (`possession(e)`, `same_possession(a, b)`, `within possession` for events already seen) work on an open possession. Rules that need the end ("across the whole possession" in P08) are evaluated when it closes, so a streaming run reports them at that moment, not before. An offline run gives the same answers; it just sees the close in advance.
- A dead-ball stop does not end it (D-005). A throw-in or free kick taken by the same team does not change the holder. One taken by the other team does, because the restart is that team's controlling event.
- StatsBomb's own `possession` and `possession_team` are kept as optional extras, for diagnosing disagreements only.
- Why: StatsBomb has it, Metrica does not, IDSSE's `BallPossessionPhase` is closer to a per-event counter (1,292 distinct values over 1,333 events in the sample), and the counterpress flag (P02) has to be rebuilt from raw primitives, so borrowing the provider's possession chain would leak its logic into our answer.
- Rejected: using the provider's possession as the definition (differs by source, not independent).
- To hand-check: after shots, clearances and keeper saves, where the rule may split or merge possessions.

**Patterns do not reset when possession changes (proposed).** Possession is a scope the author asks for, not a default boundary. A pattern may say `within possession`, which confines the matched events to one possession.
- Why: P01 and P02 cross a possession change by design (the opponent's pass, then our regain), so a default reset would stop them matching. P10, P11, P13, P20 and P32 are written about one team's passage of play and ask for the scope.
- Rejected: reset on every change (breaks P01, P02, P23); never scope (P10, P11 would need hand-written checks).

**Related definitions.** A **change of holder** is the start of a possession by a team other than the previous holder (1.8). A **turnover** (D-021, P02, P23, P24) is a change of holder that happens in open play. [PROPOSED review edit]
- The turnover is at the time of the new possession's first controlling event (the regain), and the team that lost the ball is the previous holder.
- It is an *open-play* turnover when that first controlling event has `restart` = open play (D-020). If it is a goal kick, throw-in, corner, free kick, penalty or kick-off, the ball went dead first and the change is a dead-ball change, not a turnover. P02 asks for an open-play turnover, and P03 starts from one.
- Examples: a pass intercepted, a tackle won, or a goalkeeper catching a shot are open-play turnovers. A shot that goes wide, followed by the other team's goal kick, is not. A shot saved for a corner is not (the next controlling event is the corner by the same team).
- If the first controlling event's `restart` is unknown (D-022), the turnover is unknown, not false.
- P23's "loses the ball" is read the same way, so the ball going out of play is not a loss. If the team wants that included, it needs a second named test (`change_of_holder`), which this decision leaves available but does not use. "Regain" in the press-trap (any touch or established control) is a separate open question and is not decided here. A frame's holder is the holder at the latest event at or before the frame time, using the event-to-frame rule in 1.7.

### 1.9 Zone **[confirmed by Kevin, including the items tagged proposed below; team not yet confirmed]**

A **zone** is a named region of the canonical pitch (1.6). `loc IN Z` tests whether a point is inside it.

```
Region = a set of points in the canonical pitch
Zone   = { name : string, region : Region }
```

**Names that say left, right, third or attacking depend on whose view is meant (proposed).** A zone is written `Name@R`, with `R` a role (1.2). `@US` is the default. `Name@OPP` is the same region seen from the opponent's side, which is the canonical region mirrored in x and y (1.6).
- Why: canonical coordinates point toward the goal `US` attacks, so `y > 0` is `US`'s left. P01's `b.location IN LeftBuildupThird` applies to an `OPP` pass, so "left" could mean our left or theirs. The author must choose. `LeftBuildupThird@OPP` is x >= L/6 and y <= -W/6 (x >= 17.5 and y <= -11.33 on 105 x 68); `@US` would be the opposite side of the pitch. This is a fourth ambiguity, next to the three in the program document.
- Rejected: names fixed to the canonical view (silently wrong for opponent events); a view picked automatically from the event's team (hides the choice).

**Library of zones (placeholder numbers).** In the `US` view, in canonical metres. [PROPOSED review edit] Boundaries are fractions of the pitch (`L`, `W` from `Match.pitch`), so zones scale with the pitch; the metre values below are for 105 x 68. The reference interpreter does not read `Match.pitch` yet and always uses 105 x 68, which is also the assumed size for StatsBomb and Metrica.
- Thirds by x: `DefThird` (x <= -L/6, i.e. -17.5), `MidThird`, `AttThird` (x >= L/6, i.e. 17.5).
- Halves: `OwnHalf` (x <= 0), `OppHalf` (x >= 0), as in 1.6.
- Lateral thirds by y: `Left` (y >= W/6, i.e. 11.33), `Centre`, `Right` (y <= -W/6, i.e. -11.33).
- Zones combine by intersection: `LeftBuildupThird` = `Left` and `DefThird`.
- The author can also define a zone, as a condition on a point's `x` and `y` (D-068): `ZONE Wide AS abs(y) >= 20.16m;`. Only `<=` and `>=` joined by `AND` and `OR` are allowed, so the zone is closed. It is written in the `US` view in canonical metres and does not scale; `Wide@OPP` mirrors it. It is used like a built-in zone, and cannot reuse a built-in zone's name. Shared ones are in `queries/lib/zones.pql`. Distances in queries (`15m`) are always metres and do not scale.
- The numbers are placeholders: the sources give none (P01, P12, P16), and StatsBomb's own 120 x 80 lines are not the same as ours after conversion. Review them against hand-checked cases.

Zones are closed (the boundary belongs to the zone) and may overlap. A zone is a `Region`, so the visible-area rule (1.5) can test whether it lies inside `seen`. A point whose position is unknown follows 1.5.

### 1.10 Interval **[confirmed by Kevin, including the items tagged proposed below; team not yet confirmed]**

An **interval** is a stretch of game-clock time inside one period.

```
Interval = { period : 1..4, start : t, end : t }      -- start < end; start included, end not: [start, end)
```

A single tracking frame is the interval `[t_k, t_k + 0.04 s)`, as in 1.7, and a run of frames `i..j` is `[t_i, t_j + 0.04 s)`. A 360 frame is an instant, not an interval. An interval cannot span two periods (D-005). Events and frames use the same clock (1.7), so an instant `t` is *in* an interval if `start <= t < end`. An event between two frames sees the earlier one (1.7), so it is in the interval exactly when that frame is. [PROPOSED review edit: was closed at both ends, which dropped the last 0.04 s and contradicted 1.7] This is how instantaneous events and interval-valued state meet. An event between two frames sees the earlier one (1.7).

**State over time gives definite and possible intervals (proposed).** A condition on positions (for example "speed > 7 m/s", "back line below 30 m") is evaluated frame by frame to true, false or unknown (1.5). Frames in a tracking feed are 0.04 s apart. Then:
- a **definite interval** is a maximal run of consecutive frames where the condition is true,
- a **possible interval** is a maximal run where it is true or unknown (so each contains the definite ones inside it).

"Holds throughout [a, b)" is true if every frame in [a, b) is true, false if any frame is false, and unknown otherwise.
- Why: the program document asks for interval semantics, and this is the same true / unknown / false meaning as 1.5 applied along time.
- Operations the corpus needs (written in section 2): `in` (instant inside interval), `throughout` (P05 "only engage", P08 "across the whole possession"), `meets` (P28: the second movement starts where the first ends, i.e. `first.end = second.start`; consecutive runs of frames meet exactly), `for at least d` and a largest gap to bridge (P14 runs, P28 "no pause").
- Used by: a possession (1.8) is an interval with a team. Event `end` and `during`, if added later (1.7), use this same type.
- Only tracking has regular frames, so episodes are built from tracking. 360 frames are single instants.

**Still open in 1.10:** negation over intervals ("never" or "no ... during"), and repetition (open questions above).

### 1.11 PlayerSet **[PROPOSED, to be approved]**

A **player set** is a team's players as seen in one frame, used for counting and quantifying ("at least three of our players ahead of the ball").

```
PlayerSet = { listed : [PlayerPos], unseen : int, seen : Region }   -- PlayerPos and `seen` are defined in 1.5
```

`players(R, t)` (1.3) gives the players on the pitch. Evaluated against the frame at `t` it gives a `PlayerSet`: `listed` are the players with a position in the frame, `unseen` is how many more are on the pitch but outside `seen` (always 0 on a tracking frame), and `seen` is copied from the frame. The set needs `seen` because the rule in 1.5 asks whether a region such as a zone lies inside it. The keeper is known from `keeper(p, t)` (1.3): if the keeper is not listed, they are one of the unseen, and "drop the keeper" lowers `unseen` by one. [PROPOSED review edit] In a 360 frame the listed players have no identity (1.3), only the actor is linked to a `Player`.

Operations the corpus needs (written in section 2):
- filter by a position condition: in a zone, ahead of or behind the ball, within a distance of a point;
- drop the keeper (P23 "outfield players");
- `count`, `exists`, `all`;
- order by a coordinate and take the `n`-th ("last defender", "second-last defender, counting the keeper": P14, P30).

Every operation follows the rule in 1.5. A filter that cannot tell whether an unseen player passes gives a count as a range, and `exists`, `all` and the comparison on the count come out true, false or unknown (D-027).
- Why: the count in P01 and the shape tests in P08 and P09 are over sets of positions, not named players, and sets must carry what was not seen.
- Rejected: a plain list of listed players (would silently treat unseen players as absent).

`Role` (`US` or `OPP`) is already defined in 1.2 and needs no section of its own. Roles inside a pattern such as "the passer" are pattern variables bound to events (section 3).

## 2. Type system

**[PROPOSED by Kieran, approved by Kevin]** Says what kinds of values exist and what each operation accepts. A query that breaks a rule here is rejected before it runs. Spellings are not final: section 3 fixes how they are written.

### 2.1 Types

| group | types |
|---|---|
| things | `Event`, `Player`, `PlayerSet` (1.11), `Possession` (1.8), `Frame` (1.5) |
| place | `Location`, `Zone` (1.9) |
| time | `Instant`, `Interval` (1.10) |
| measures | `Number`, `Distance`, `Duration`, `Speed`, `Angle` |
| other | `Truth`, `Role` (`US`, `OPP`), `Side` (`Left`, `Right`), `EventType`, `RestartType` (values listed in 1.4 and D-019) |
| collections | `List<T>`, e.g. the events matched by a repeated step |

### 2.2 Units (D-035)

- A literal carries its unit: `15m`, `8s`, `2m/s`, `45deg`, `0.75`.
- `+`, `-` and comparisons need the same type on both sides.
- `Distance / Duration` is a `Speed`. `Speed * Duration` is a `Distance`. A measure divided by the same measure is a `Number`. A measure times or divided by a `Number` keeps its type.
- `Instant - Instant` is a `Duration`, and needs both in the same period; across periods the result is none (a condition on it is false), because the period is data and not known before the query runs. `Instant + Duration` and `Instant - Duration` are `Instant`s.
- An `Angle` is wrapped to the range -180deg to 180deg after every `+` or `-`, so 350deg and -10deg are the same angle (D-044). `abs` of an `Angle` is between 0deg and 180deg.

### 2.3 Truth, none and unknown

- A condition has type `Truth`: true, false or unknown. `AND`, `OR` and `NOT` are three-valued (D-027).
- A field that does not apply is **none**: a condition on it is false. A field the source should have but does not is **unknown**: a condition on it is unknown (D-022).
- A count over a `PlayerSet` with unseen players is a range of `Number`s. A comparison with a range is true if it holds for every value in it, false if for none, unknown otherwise (D-027).
- Reading a field from a none value gives none (so `carrier(t).team` is none when nobody has the ball, and a condition on it is false). `carrier(t)` and `e.recipient` can be none; the types stay plain `Player`, with no `Player?`.
- Arithmetic on a range works value by value and gives a range (`count(S) + 1` is a range). `max`, `min` and `mean` of a range-valued measure follow the same rule. Only a comparison turns a range back into a `Truth`.

### 2.4 Repeated steps are lists (D-036)

An event step without repetition binds an `Event`. A step with `+`, `*` or `{n,}` binds a `List<Event>` in event order. State, possession and player steps bind other things and cannot repeat (D-067).
- A field cannot be read from a list: `b.location` is rejected.
- Write which one is meant: `b.first`, `b.last`, `ALL x IN b WHERE ...`, `EXISTS x IN b WHERE ...`, `count(b)`. [`ANY` renamed `EXISTS`, D-051]
- On an empty list, `first` and `last` are none, `ALL` is true and `EXISTS` is false.

### 2.5 Operations

| operation | takes | gives |
|---|---|---|
| `e.location`, `e.end_location` | `Event` | `Location` |
| `e.t`, `gameclock(e)` | `Event` | `Instant` (the two spellings are the same; the game clock, 1.7) |
| `x`, `y` inside `S WHERE ...` | a player position in `S` | `Distance` (same as `loc.x`, `loc.y`) |
| `ball(t)` | `Instant` with a frame | `Location` of the ball in that frame |
| `e.team` / `e.type` / `e.restart` | `Event` | `Role` / `EventType` / `RestartType` |
| `e.player`, `e.recipient` | `Event` | `Player` (can be none, 2.3) |
| `p.team` | `Player` | `Role` |
| `loc.x`, `loc.y` | `Location` | `Distance` (from the centre spot) |
| `loc IN z` | `Location`, `Zone` | `Truth` |
| `distance(a, b)` | two `Location`s (a `Player` or set member stands for its position at the frame, D-060) | `Distance` |
| `angle_from_straight_back(e)` | `Event` with an end location | `Angle` |
| `closing_speed(p, q)` | two `Player`s, at a frame | `Speed` |
| `lowest_line(n, gap, min, x OF S)`, `highest_line(...)` | `Number`, `Distance`, `Number`, a coordinate over a `PlayerSet` (D-062) | `Distance` |
| `position(p, t)` | `Player`, `Instant` (tracking only, D-061) | `Location` |
| `players(R, t)` | `Role`, `Instant` | `PlayerSet` |
| `S WHERE condition` | `PlayerSet` | `PlayerSet` |
| `count(S)`, `count(L)` | `PlayerSet` or `List` | `Number` |
| `max`, `min`, `mean` of a measure | `PlayerSet` or `List` | that measure |
| `possession(e)` | `Event` | `Possession` |
| `same_possession(a, b)` | two `Event`s | `Truth` |
| `abs(m)` | any measure | same type |
| `carrier(t)` | `Instant` with a tracking frame | `Player`, or none |
| `opposite(s)` | `Side` | the other `Side` |
| `t IN i` | `Instant`, `Interval` | `Truth` |
| `throughout(c, i)` | a frame condition, `Interval` | `Truth` |
| `meets(i, j)` | two `Interval`s | `Truth` |
| `for_at_least(L, d)` | `List<Interval>`, `Duration` | `List<Interval>` |
| `bridge(L, d)` | `List<Interval>`, `Duration` (largest gap) | `List<Interval>` |

The interval rows only give signatures. Their meaning is in 1.10, and spellings are fixed in section 3. In the press-trap, "at least three players ahead of the ball" at the regain is `count(players(US, r.t) WHERE x > ball(r.t).x) >= 3`.

**The frame at an instant.** `ball(t)` and `players(R, t)` read the frame at `t`. On tracking data that is the last frame at or before `t` (1.7). On StatsBomb 360 data a frame belongs to an event, so `e.t` stands for the 360 frame attached to `e` (`frames360`, 1.1). An instant with no frame, such as `e.t + 2s` on 360 data or an event with no 360 frame, gives unknown for any condition that reads it.

`turnover` and `regain` are named event tests, defined in section 3.

**The player with the ball (D-038).** `carrier(t)` is the nearest player of the team in possession (1.8), if within `carrier_radius` of the ball (a named constant, default 2 m). Otherwise it is none (for example while a pass is travelling).

**Side variables (D-039).** `FOR s IN {Left, Right}` runs the pattern once for each value; `s` is a `Side` and `opposite(s)` is the other one. A `Side` can be used wherever a `Zone` is expected: it means the lateral third of that name (1.9), in the `US` view unless written `@OPP`.

### 2.6 Helpers and states (D-037)

- `DEFINE name(args) AS expression` names an expression. Its type is the expression's type. Arguments are written without types. Each call is checked by typing the body with the types of that call's arguments, and a call that does not fit is rejected (D-045). A definition cannot use itself, directly or through another.
- A condition evaluated frame by frame over time gives a `List<Interval>`, definite and possible (1.10).

### 2.7 Rejected, with the reason

| query text | why |
|---|---|
| `r.location <= 8s` | a `Location` is not a `Duration` |
| `distance(a, b) <= 8s` | a `Distance` is not a `Duration` |
| `b.location IN OppHalf` where `b` is repeated | `b` is a list |
| `r.t - b.t <= 8` | `8` has no unit |
| `opposite(OppHalf)` | `OppHalf` is a `Zone`, not a `Side` |
| `b.first` where `b` is not repeated | `first` needs a list (2.4) |
| `max(players(US, t))` | a `Player` is not a measure, so there is nothing to take the maximum of |
| `NOT r.location` | a `Location` is not a `Truth` |

None and unknown values are not errors (2.3), so they never appear in this table.

**Still open in 2:** negation and repetition over intervals (1.10, section 4).

## 3. Syntax **[PROPOSED by Kieran, to be approved]**

Syntax follows what the corpus patterns and the semantics need, not the shape of the English sentences they came from (D-046). Two parts: **3.1** says what a pattern is made of (the constructs); section 4 gives each construct its meaning. **3.2** says how an analyst writes each construct. 3.2 can change without invalidating section 4.

### 3.1 Abstract syntax

```
Program    = { includes : [path], zones : [ZoneDef], definitions : [Definition], patterns : [Pattern] }
ZoneDef    = { name, test : Truth over x and y }              -- D-068
Pattern    = { name, scope, sides?, steps : [Step], condition : Truth, result : Result }
scope      = Any | WithinPossession                          -- D-054
sides      = (var, [Zone])                                   -- run once per zone (D-039)

Step       = EventStep      { name, type : StepType, test : Truth, min : Number, repeats, after?, before? }
           | StateStep      { name, state : Definition, args }        -- binds an Interval (D-067)
           | PossessionStep { name, test : Truth }                    -- binds a Possession
           | PlayerStep     { name, test : Truth }                    -- binds a Player
StepType   = event | an EventType | controlling | a Definition of one event (regain, turnover)
             -- min = 1 for a plain step, n for {n,}, 1 for +, 0 for *;  no maximum (D-049)
             -- a step that does not repeat binds an Event, a repeating one binds a List<Event> (2.4)
             -- after, before : Instant   (override of the default order, D-047)

Truth      = Compare(Value, op, Value) | In(Value, Zone | Interval | {Value}) | NotIn(...)
           | And(Truth, Truth) | Or(Truth, Truth) | Not(Truth) | Call(a test)
           | Exists(var, Set, Truth) | All(var, Set, Truth)          -- D-051
           | Absent(var, StepType, test, from : Instant, to : Instant)   -- D-050

Value      = Literal(number, unit) | a name | Part(step, part) | Call(function, [Value])
           | Arithmetic(Value, + - * /, Value) | Abs(Value)
           | Count(Set)                                              -- D-051
           | Agg(max | min | mean | sum, Value over Set)             -- D-052, D-063
           | Pick(lowest | highest, n, Value over Set)
           | Line(lowest_line | highest_line, n, gap, min, Value over Set)   -- D-062
part       = t | first | last | start | end | period | clock | field
             -- period and clock are parts of an instant [PROPOSED]
Set        = players(Role, Instant) | List<Event> | List<Interval> | Set filtered by Truth

Definition = { name, params, body : Value | Truth | State }          -- D-053
State      = { test : Truth, min_length : Duration, bridge? : Duration }

Result     = Clip(Instant, Instant) | At(Instant) | Steps([name])    -- D-055
```

Built-in calls (D-053):
- events: `gameclock`, `angle_from_straight_back`, `next`, `prev`, `controlling`, `change_of_holder`
- possession and score: `possession`, `same_possession`, `has_ball`, `score`
- players and ball: `players`, `keeper`, `ball`, `distance`, `position`, `speed`, `velocity`, `closing_speed`, `carrier`
- other: `abs`, `opposite`
- intervals: `throughout`, `meets`, `for_at_least`, `bridge` (signatures in 2.5, meaning in 1.10). The checker does not accept these yet; no query calls them.

Everything tactical (`regain`, `turnover`, `last_line`, `forward_run`, `in_shape`) is a `Definition` in the shared library, `queries/lib/`.

### 3.2 Concrete syntax

```
program  ::= (include | zonedef | define | pattern)*
include  ::= "INCLUDE" path ";"
zonedef  ::= "ZONE" name "AS" truth ";"        -- truth: only x, y, literals, <=, >=, AND, OR
define   ::= "DEFINE" name "(" [name ("," name)*] ")" "AS" body ";"
body     ::= arg | "STATE" truth "FOR" ">=" value ["BRIDGE" value]

pattern  ::= "PATTERN" name "ON" "match" name ["WITHIN" "POSSESSION"]
             ["FOR" name "IN" "{" name ("," name)* "}"] ":"
             step+ ["WHERE" truth] "RETURN" result ";"
step     ::= name ":" name "(" [truth ("," truth)*] ")" [repeat] (("AFTER" | "BEFORE") value)* [";"]
repeat   ::= "+" | "*" | "{" count "," "}"
result   ::= "clip" "(" value "," value ")" | "instant" "(" value ")" | name ("," name)*

truth    ::= conj ("OR" conj)*
conj     ::= test ("AND" test)*
test     ::= "NOT" test | absent | value [op value] | value ["NOT"] "IN" value
absent   ::= "NOT" "EXISTS" name ":" name "(" [truth ("," truth)*] ")" "BETWEEN" value "AND" value

value    ::= term (("+" | "-") term)*
term     ::= unary (("*" | "/") unary)*
unary    ::= "-" unary | primary ("." name)*
primary  ::= literal | name | zone | call | quant
           | "(" truth ")" | "|" value "|" | "{" [value ("," value)*] "}"
zone     ::= name "@" name
call     ::= name "(" [arg ("," arg)*] ")"
quant    ::= ("EXISTS" | "ALL") name "IN" value "WHERE" test
arg      ::= truth ["WHERE" truth] | value "OF" value ["WHERE" truth]
```

The words the grammar uses:

| term | meaning |
|---|---|
| `name` | a letter or `_`, then letters, digits or `_`. Case matters. It cannot be a reserved word |
| reserved words | `PATTERN ON WITHIN POSSESSION FOR IN WHERE RETURN AFTER BEFORE AND OR NOT EXISTS ALL BETWEEN DEFINE AS STATE BRIDGE OF INCLUDE ZONE`. `match`, `clip` and `instant` are not reserved |
| `literal` | a number such as `8` or `0.75`, with an optional unit written against it: `m` (metres), `s` (seconds), `min` (minutes, stored as seconds), `deg` (degrees), `m/s`. Only `m/s` may have a space before it |
| `count` | a whole number with no unit |
| `op` | `=`, `!=`, `<`, `<=`, `>`, `>=`. Comparisons do not chain: `1 < x < 3` is rejected |
| `path` | the text up to the `;`, relative to `queries/`, such as `lib/zones.pql` |
| comment | `--` to the end of the line |

A name that is not a step, variable, field, zone or definition is read as a fixed value, such as `succeeded`, `open_play` or `Pressure`. A misspelt or missing field is therefore not always reported.

Rules for reading it:
- **Order (D-047).** Event steps happen in the order written. `AFTER` and `BEFORE` override that for a step, as for the presses in P01. State, possession and player steps have no default order (D-067, 4.5).
- **Where a condition goes (D-048).** A test on one step is written in the step's brackets. A test that compares steps, or counts, goes in `WHERE`.
- **Commas and bare names.** Commas between tests mean `AND`. A name standing alone between them is an argument (`p` in `forward_run(p)`), not a test, so only a state step may have one. Inside a step's brackets, or after `set WHERE`, a bare field name (`team`, `location`, `x`, `keeper`) belongs to the event or player being tested.
- **State steps** take the state's arguments in the brackets: `r : forward_run(p)`.
- **Library tests as step types.** `r : regain(team = US)` means an event for which `regain` is true and whose team is `US`.
- **Overrides.** A step has at most one `AFTER` and one `BEFORE`, in either order.
- **Binding.** From loosest to tightest: `OR`, `AND`, `NOT`, comparisons and `IN`, `+ -`, `* /`, unary `-`, then `.` and `@`. The condition after `EXISTS ... WHERE` or `ALL ... WHERE` is one `test`, so join two with brackets.
- **Semicolons.** A step ends with `;`. The last step before `WHERE` or `RETURN` may leave it out.
- **Includes.** Paths are relative to `queries/`.
- **Naming a step's parts (D-056).** `.t`, `.first`, `.last`, `.start`, `.end`, the fields of what the step binds, and `next(x)`, `prev(x)`. An instant also has `.period` and `.clock` (P21) [PROPOSED].
- **Units (D-035).** A measure carries its unit, as in 2.2. Counts and ratios are plain numbers.

## 4. Semantics **[PROPOSED by Kieran, to be approved]**

Plain-English rules, one construct at a time. Every condition has a value of true, false or unknown (1.5, 2.3). Section 4 says how those values combine into a match, and which matches are returned.

### 4.1 A step matches an event

A step `s : type(test)` is satisfied by an event `e` when `e` has that type and `test` is true for `e`. The value of the step for `e` is the value of `test` (true, false or unknown, by 1.5). An event whose type the source cannot supply gives unknown (D-019). A step that reads tracking at `e.t` reads the last frame at or before `e.t` (1.7).

### 4.2 Sequences and repetition

**Order.** This applies to event steps only; other steps are skipped over (D-067, 4.5). Candidate events are chosen so that a step comes after **every** event of **every** earlier event step, in the total order (`period`, `t`, `seq`, 1.7). For a repeated step that means after the last event of its list (D-057). All events of a match are in one period (D-005). Other events may sit between steps (D-034).

**Overrides.** `AFTER x` and `BEFORE y` replace the default for that step only. On a repeated step, `AFTER x` constrains its first event and `BEFORE y` its last (D-058). Later steps without an override still come after it.

**Repetition.** A step with minimum `m` binds a list of at least `m` events of that type that pass `test`, all between its neighbours (or its overrides). A repeated step takes **every** qualifying event in that stretch, not a subset (D-033). A repeated **last** step with no `BEFORE` has no neighbour to close the stretch: under `WITHIN POSSESSION` it runs to the end of the possession, and `WHERE` is tested on that whole list; otherwise the match ends at the earliest event where it holds (4.6). A repeated **first** step needs something to end it: its own `BEFORE`, or a later step with no `AFTER` or `BEFORE`. Otherwise the pattern is rejected. A `*` step with no events binds an empty list. Conditions that read a list (`first`, `last`, `count`) follow the list's events.

**Unknown inside a list.** An event whose `test` is unknown is *possibly* in the list. The list's count is then a range (lowest: only the true events, highest: true plus unknown), and comparisons on it follow 2.3. The minimum `m` is met for certain only by true events; if it needs unknown ones, the step is unknown. `EXISTS` is true only through a certain member, and `ALL` is false only through one. A condition that reads `.first` or `.last` when that event is only possibly in the list is unknown. A condition that does not read the list is not affected.

### 4.3 The pattern condition

`WHERE` is evaluated once per candidate match, with three-valued AND, OR and NOT (D-027). A match is **true** if every step is true and the condition is true, **false** if any step or the condition is false, and **unknown** otherwise. False matches are dropped. Unknown matches are kept as *possible* and the analyst may discard them (1.5).

**Measures over a set with unseen players.** `max`, `min`, `mean`, `sum`, `lowest(n)`, `highest(n)` and the line measures give a range: the lowest and highest result over the cases where each unseen player who could pass the filter takes their smallest or largest possible value, and each possible member is in or out. If in some case there is no result (too few players), the value may be none, and a comparison that would otherwise be true is unknown.

### 4.4 Negation

**Over events.** `NOT EXISTS x : type(test) BETWEEN a AND b` looks at events of that type with `a <= t <= b` by the clock (the window rule, 1.7), so a tied event counts. It is
- **false** if some event in the window definitely matches (`test` true),
- **unknown** if none definitely matches but some possibly does (`test` unknown), or if the source cannot supply the type,
- **true** otherwise.

Events in the window are checked whatever their team, so the author names the team in `test` (D-008). Events already bound to the pattern's own steps are not counted, so `BETWEEN p AND s` does not find `p` itself. A window is cut at the start and end of its period, since no play happens outside it; data missing inside a period is not detected.

**Over state.** "Never" over a state interval is `NOT` of "holds at some frame", which is the same as "holds at no frame": true if every frame in the window is false, false if any frame is true, unknown otherwise (the mirror of "throughout" in 1.10). Negation is therefore always asked about a window, never about an open-ended future.

### 4.5 State and intervals

A `STATE` definition gives definite and possible intervals (1.10). `FOR >= d` keeps only intervals at least `d` long: the definite ones must be `d` long by definite frames, the possible ones by definite or unknown frames. `BRIDGE g` joins two intervals separated by a gap of at most `g`, where the gap frames are false. An unknown frame is never a gap (it stays part of the possible interval, D-059). An event tests a state at its own time `t` (is `t` inside an interval, 1.10).

**Steps that are not events (D-067). [PROPOSED, to be approved]**

| step | binds | value |
|---|---|---|
| `m : some_state(args)` | one `Interval` of that state | true or unknown, below |
| `s : possession(test)` | one `Possession` (1.8) | the value of `test` |
| `p : player(test)` | one `Player` of the match | the value of `test` |

- A state step binds the whole interval, so `m.start` and `m.end` can be read. It runs over each possible interval (1.10) after `BRIDGE` and `FOR`. If that interval contains definite intervals that pass `FOR`, the step binds each of them, with value true. Otherwise it binds the possible interval, with value unknown.
- These steps take no part in the default order. Writing one before another says nothing about time: every time relation is written in `WHERE` (for example `l.start >= h.end`).
- They cannot repeat, and they take no `AFTER` or `BEFORE`.
- Event steps in the same pattern keep their order among themselves (4.2).
- An interval's `end` is known only when it closes, so a streaming run reports such a match then (4.7).

### 4.6 Which matches are returned (D-033)

When several matches end at the same event, one is returned: a true match before an unknown one, then the one that starts earliest, then the lowest `seq` for each step in order. Matches that share a start event are reported once: a true one before an unknown one, then the earliest ending event. With `FOR side IN {...}`, the pattern runs once per zone (D-039) and each run has its own matches. With `WITHIN POSSESSION`, all steps must fall in one possession (1.8).

### 4.7 Offline and streaming give the same answers

A streaming run sees events and frames in time order and no future frames (Tier-1). The meaning above is written so that this makes no difference to the answer, only to *when* it is known:
- a match whose last step has arrived and whose conditions use only earlier or equal times is reported at that step;
- a negation window `[a, b]` is decided only when the clock passes `b`, and a possession-based rule only when the possession closes (1.8). The match is reported then;
- a match waiting on two of these, such as a negation window and a closing possession, is reported at the later one;
- events tied at the same `t` as the current event are not final until the clock moves past `t`, since the order inside a tie can still change what a window holds (1.7).

An offline run reads the same data in one pass and reports each match with the same truth value. A true match is never withdrawn once reported. An unknown one may later be replaced by a true one from the same start event (4.6). A match that ends in a repeated last step under `WITHIN POSSESSION` is reported when the possession closes. This is the claim the hand-worked press-trap runs (offline and streaming) are meant to check.

**Still open in 4:** P02 needs a rewrite: it wants one match for every pressing action, but 4.6 keeps one per start event, so only the first press after each turnover is returned. 4.6 also does not say which match to keep when steps are intervals and there is no ending event. Also open: whether the "possible" matches should carry a reason (which player was unseen).

## Decision log

Template:

### D-001: Both IDSSE and Metrica are 25 Hz tracking sources (PROPOSED, not agreed with the team)
- **Status:** proposed. Originally written as IDSSE with Metrica as fallback. The team plan is now to use both, plus StatsBomb. [PROPOSED review edit] Zesan and Bashir have not confirmed. Confirmed by freeze.
- **Decision:** IDSSE (DFL, 105x68 centred, all players tracked, synced official events) and Metrica (3 anonymised games, positions only, own event file) are both tracking sources. StatsBomb stays the source for events, 360 frames and labels.
- **Why:** IDSSE gives full visibility, named matches and 7 matches for a holdout. Metrica has clean timing (events carry frame numbers, 1.7) and a second source shows the language does not depend on one provider's format.
- **Costs:** two mappings for events and tracking; IDSSE events are DFL format and need a mapping; about 400 MB of XML tracking per match; Metrica's 105 x 68 pitch size is an assumption (1.6); hand-checking tracking patterns happens on two sources. `CLAUDE.md` goal 2 ("2-3 tracking predicates on Metrica") needs rewording.
- **Independence:** IDSSE's own speed and acceleration come from the same positions, so they check our arithmetic but are not independent evidence (D-025).
- **Affects:** 1.1 (source list, now `statsbomb | idsse | metrica`), 1.3 and D-017 (on-pitch rules for both), 1.5, 1.6 (Metrica row), 1.7, D-007.
- **Rejected:** Metrica only (anonymous, positions only); IDSSE only (no second source, one provider's timing issues).

### D-002: One query runs on one match (1.1)
- **Decision:** a query is evaluated on one match at a time. Results over many matches are the union, tagged with match id.
- **Why / forced by:** every corpus pattern happens inside one game (P01).
- **Rejected:** cross-match queries (no corpus pattern needs them).
- **Status:** agreed Kieran (reviewing cheeno's 1.1); team not yet confirmed. Confirmed by freeze.

### D-003: `US` is set per run; default is to run both teams (1.1)
- **Decision:** the query names `US` and `OPP`. A run binds `US` to one team. By default we run twice, once per team, and tag each result with the `US` team. The analyst can fix `US` to run one side.
- **Why / forced by:** patterns are written from one side (P01, P02, P23); the 1.6 mirroring needs `US` known; scoring against StatsBomb's counterpress flag (P02) needs both teams.
- **Rejected:** fixing `US = home` (misses half the matches).
- **Status:** agreed Kieran; team not yet confirmed. Confirmed by freeze.

### D-004: Periods 1-4 only (1.1)
- **Decision:** periods 1-2 are the halves, 3-4 are extra time. Period 5 (penalty shootout) is dropped at load.
- **Why / forced by:** shootouts have no open play; shootout kicks could falsely match shot patterns (P20).
- **Rejected:** keeping period 5 as an ordinary period.
- **Status:** agreed Kieran; team not yet confirmed. Confirmed by freeze.

### D-005: No pattern crosses a period boundary, but patterns may cross dead-ball stops within a period (1.1, 1.7)
- **Decision:** a match of a pattern lies inside one period. Dead-ball stops inside a period (corners, free kicks, throw-ins, injury stops) do not break a pattern; the game clock keeps running (1.7).
- **Why / forced by:** half-time and the extra-time break are real stoppages (teams swap ends, possession restarts). Set-piece patterns ("corner, then a shot within 8 s") must cross dead-ball stops.
- **Rejected:** allowing windows across periods; banning all stoppages (breaks set-piece patterns).
- **Status:** agreed Kieran; team not yet confirmed. Extends cheeno's 1.1 wording, which only covered period boundaries. Confirmed by freeze.

### D-006: Score is computed at a moment from goal events (1.1)
- **Decision:** `score(team, t)` counts goals before instant `t`. Final score is not stored.
- **Why / forced by:** P21 needs the score mid-game; a stored final score leaks the future into a streaming run.
- **Note:** StatsBomb goals = shots with outcome Goal plus own goals. IDSSE goals need their own mapping (`ShotAtGoal/SuccessfulShot`, own-goal events to check).
- **Status:** agreed Kieran; team not yet confirmed. Confirmed by freeze.

### D-007: Events and tracking join only within an IDSSE match (1.1)
- **Decision:** a pattern gets events and tracking only from the same source and match. Event-only patterns run on StatsBomb (and can be scored against its labels). Mixed patterns (P04, P18, P21) run on IDSSE with its own events, or on Metrica with its own events (to verify). StatsBomb is never mixed with tracking.
- **Why:** StatsBomb events and IDSSE/Metrica tracking never cover the same game.
- **Checked on the samples:** IDSSE events (full match: 1715 events) cover passes, crosses, shots, tackles, ball claiming, fouls and set pieces, but have no Pressure, Carry, Ball Receipt or Dribble events and no counterpress flag. 108 `Delete` events retract earlier events and must be applied at load. Metrica events have the same gaps. On IDSSE, pressure, carry and receipt are derived from tracking.
- **Depends on:** D-001 (both IDSSE and Metrica, proposed). The rule is the same for each source with its own events. [PROPOSED review edit]
- **Status:** agreed Kieran; team not yet confirmed. Confirmed by freeze.

### D-008: Queries name roles, never teams (1.2)
- **Decision:** the language has no team literals. `team = US` compares with whichever team the run bound to `US` (D-003).
- **Why / forced by:** every corpus pattern is written from a point of view (P01, P02, P23); a query naming a club can't be reused.
- **Rejected:** team names or ids in queries.
- **Status:** agreed Kieran (reviewing Kevin's 1.2); team not yet confirmed. Confirmed by freeze.

### D-009: Exactly two teams; officials and the ball are not teams (1.2)
- **Decision:** every player is on exactly one of two teams. Referees are dropped at load. The ball is its own object.
- **Why:** `US`/`OPP` and the mirroring in 1.6 need every player on one side.
- **Rejected:** a third "neutral" group for officials.
- **Status:** agreed Kieran; team not yet confirmed. Confirmed by freeze.

### D-010: No declared formation; shape comes from coordinates (1.2)
- **Decision:** the team sheet's formation (e.g. 4-2-3-1) is not queryable. Shape patterns (P05, P08-P09, P22) are computed from player coordinates in a frame.
- **Why:** the label can be wrong, and real shape changes within a match. IDSSE and Metrica have no formation label anyway.
- **Rejected:** `formation` as a team attribute.
- **Status:** agreed Kieran (it was marked "proposed" by Kevin); team not yet confirmed. Confirmed by freeze.

### D-011: Team details are not queryable (1.2)
- **Decision:** manager, country, gender and similar go into descriptive match data only.
- **Why:** no corpus pattern uses them.
- **Status:** agreed Kieran; team not yet confirmed. Confirmed by freeze.

### D-012: Team measures are functions, not stored fields (1.2)
- **Decision:** width, back-line height and compactness are computed from a team's player coordinates at an instant (see 1.5 and section 2).
- **Why:** they change every frame.
- **Status:** agreed Kieran; team not yet confirmed. Confirmed by freeze.

### Deferred from 1.2
- "Which team has the ball" is not a team attribute. It belongs to the possession question (open).

### D-013: Queries name no players (1.3)
- **Decision:** the language has no player literals. Patterns describe players by what they do or where they are ("the passer", "players ahead of the ball"). Names and shirt numbers go into descriptive match data.
- **Why:** patterns are not player-specific; no corpus pattern names a player.
- **Rejected:** player names or ids in queries. To look at one player, filter the results.
- **Status:** agreed Kieran (reviewing Kevin's 1.3); team not yet confirmed. Confirmed by freeze.

### D-014: Goalkeeper is the only declared position (1.3)
- **Decision:** `keeper(p, t)` is part of the data model. Other roles (full-back, winger, centre-back) are computed from coordinates, not taken from labels.
- **Why / forced by:** P23 and P30 need keeper versus outfield; every source can give it. Labels can be wrong and roles shift during play. Patterns that say "full-back" (P04, P31) will need a coordinate-based definition (to design).
- **Checked:** IDSSE match info marks starting keepers with `PlayingPosition="TW"`. A substitute keeper has no position listed, so a keeper coming on mid-match must be inferred from substitution events.
- **Rejected:** StatsBomb `position.name` (about 25 values) as the only meaning of "full-back"; 360 frames and Metrica don't have it.
- **[PROPOSED review edit]:** keep an optional `role_label` (unknown where the source has none) next to the coordinate definition (1.3).
- **Status:** agreed Kieran; team not yet confirmed. The `role_label` addition is new. Confirmed by freeze.

### D-015: Who is on the pitch changes over time (1.3)
- **Decision:** `players(R, t)` is the set of team `R`'s players on the pitch at instant `t`. Substitutions, temporary exits and red cards change it. It returns players, not a count or positions.
- **Why / forced by:** P01's "at least three players ahead of the ball" must exclude subs and sent-off players.
- **Rejected:** a fixed eleven per team.
- **Status:** agreed Kieran; team not yet confirmed. Confirmed by freeze.

### D-016: Lineup changes take effect at their place in the event order (1.3)
- **Decision:** a substitution, temporary exit or red card applies from the next event in the total order (1.7: period, t, seq), not from its timestamp. If a substitution and a pass share a timestamp, the substitute counts for the pass only if the pass comes later in the order.
- **Why:** tied timestamps must not give ambiguous answers. Ties should be rare (substitutions happen while the ball is dead).
- **Rejected:** applying the change at its timestamp (ambiguous on ties); letting the frame decide who is on the pitch for an event (the answer would then depend on the tie order and could give a negative `unseen`).
- **Frames:** a tracking frame sees every change from events at an earlier or equal time (event-to-frame rule in 1.7). [PROPOSED review edit] An event still uses its own place in the order for who is on the pitch; the frame only gives positions. Listed players not on the pitch at that place are ignored, and players on the pitch but absent from the frame get an unknown position (1.3). A state condition with no event uses the frame's time.
- **Status:** agreed Kieran (Kevin marked it "proposed"); team not yet confirmed. Confirmed by freeze.

### D-017: On-pitch status per source (1.3)
- **Decision (IDSSE, depends on D-001):** starters come from the match info (`Starting="true"`); changes come from substitution events.
- **Decision (Metrica, now in use with D-001):** Kevin's rule. A player is on the pitch from their first to their last non-`NaN` frame in each period. A `NaN` inside that span means on the pitch with unknown position, so conditions on that player's position evaluate to unknown. Known limit: a temporary exit also shows as a `NaN` gap.
- **Rejected:** treating every `NaN` frame as off the pitch (a short dropout would remove a player from counts like P01's).
- **Status:** agreed Kieran; team not yet confirmed. Confirmed by freeze.

### Fact recorded from 1.3 (no choice)
- StatsBomb 360 frames list positions with `teammate`, `actor` and `keeper` flags but no player ids. A query can count and quantify over positions in a 360 frame, but cannot follow one player between frames. IDSSE tracking has player ids, so following a player is possible there.

### D-018: Every source's events are converted to one shared shape (1.4)
- **Decision:** queries see one common event shape, not each source's raw fields. `type = Pass` means the same on StatsBomb and IDSSE. Source-specific detail is kept as optional extra fields.
- **Why:** one query must run on any source, and the formal semantics needs one definition of an event.
- **Rejected:** raw per-source fields (a query would only work on the source it was written for).
- **Status:** agreed Kieran; team not yet confirmed. Confirmed by freeze.

### D-019: One list of event types, each recorded or derived per source (1.4)
- **Decision:** there is one vocabulary of event types with one definition each (pass, cross, shot, tackle or duel, recovery, foul, set piece, substitution, card, goal, pressure, carry, receipt, dribble, miscontrol, interception, block, dribbled past, clearance, goalkeeper action). A source either records a type or derives it from tracking (D-007). [PROPOSED review edit: clearance and goalkeeper action added] If a source cannot supply a type at all, conditions on it are unknown, not false.
- **Why:** the language must not change with the source.
- **Open:** a derived pressure will not exactly match StatsBomb's recorded one. Needs a definition from positions, and a check of how closely it reproduces StatsBomb's.
- **Rejected:** a "core" list plus a "StatsBomb-only" list (the language itself would change by source).
- **Status:** agreed Kieran; team not yet confirmed. Confirmed by freeze.

### D-020: Stored fields on every event (1.4)
- **Decision:** `id`, `type`, `subtype`, `team` (as `US` / `OPP`), `player`, time (`period`, `t`, `seq` from 1.7), `location` (canonical coordinates, 1.6), `outcome` (succeeded, failed, not applicable), `end_location`, `recipient`, and `restart` (open play, or the kind of restart: corner, free kick, throw-in, goal kick, kick-off, penalty).
- **Why / forced by (checked against corpus v0.3.0):** end location: P03, P07, P12, P27. Recipient: P12, P18, P31. Restart: P02, P06, P13, P32.
- **Source notes:** IDSSE has `FromOpenPlay` and `Recipient` on passes. Mapping per source is still to write.
- **Status:** agreed Kieran; team not yet confirmed. Confirmed by freeze.

### D-021: Derived event concepts are defined later, not stored (1.4)
- **Decision:** turnover (P02, P23, P24), touch count (P04) and under-pressure (P24) are not stored fields. They are named definitions built from basic events, like P01's `regain` macro. How definitions are written belongs to section 3 (syntax). What each one means is a decision to make there.
- **Why:** no single event records them, and IDSSE has no receipts, so sources would record them inconsistently.
- **[PROPOSED review edit] Turnover defined (1.8):** a change of holder whose new possession starts with a controlling event with `restart` = open play. Dead-ball changes (goal kick, throw-in, corner, free kick, penalty, kick-off) are not turnovers; an unknown `restart` gives an unknown turnover. Touch count and under-pressure remain parked for section 3.
- **Why / forced by:** P02 (open-play turnover), P03, P23, P24.
- **Rejected:** any change of holder (a goal kick after a wide shot would start a counterpress window that StatsBomb does not count).
- **Status:** agreed Kieran; team not yet confirmed. Parked for section 3, except the turnover definition above, which is proposed. Confirmed by freeze.

### D-022: Missing event fields: "none" versus "unknown" (1.4)
- **Decision:** an event field is in one of three states. It has a value; it is **none** (does not apply, e.g. the recipient of a failed pass), so a condition on it is false; or it is **unknown** (the source should have it but does not, e.g. a missing location), so a condition on it is unknown.
- **Why:** a failed pass is recorded data, not missing data. In the IDSSE sample, completed passes carry a `Recipient` and unsuccessful ones do not. Treating that as unknown would wrongly turn real results into "possible".
- **Status:** agreed Kieran for now; team not yet confirmed. May change once the visible-area question (open) is settled. Confirmed by freeze.

### D-023: One frame shape for 360 freeze frames and tracking frames (1.5)
- **Decision:** both kinds share `kind`, `time`, `ball`, `seen` and `players`. 360 frames have `seen` = `visible_area`, tracking frames have the whole pitch.
- **Why / forced by:** P01 ("three players ahead of the ball") must run on either source.
- **Rejected:** two separate frame types (every pattern would be written twice).
- **Status:** confirmed by Kevin; team not yet confirmed. Confirmed by freeze.

### D-024: A frame is one instant; time-based state is built from frame sequences (1.5)
- **Decision:** frames hold positions only. Velocity, runs and compactness collapsing are defined over sequences of frames in sections 2 and 4.
- **Why:** the program document needs interval-valued state; frames already form the sequence.
- **Rejected:** storing intervals or velocities in the frame.
- **Status:** confirmed by Kevin; team not yet confirmed. Confirmed by freeze.

### D-025: Speed and acceleration are computed from positions (1.5)
- **Decision:** the language computes `speed` itself, the same on IDSSE and Metrica. IDSSE's per-frame values are optional extras used only for checking.
- **Why:** one meaning across sources. IDSSE's own values give a sanity check on our arithmetic, but they come from the same positions, so they are not independent evidence. [PROPOSED review edit]
- **Rejected:** using the provider's values in the language.
- **Open:** the time step used for the difference (section 2).
- **Status:** confirmed by Kevin; team not yet confirmed. Confirmed by freeze.

### D-026: 360 frames inherit their event's time and ball position (1.5)
- **Decision:** a freeze frame takes the time of its event (1.7). The ball is put at the event's `location` only for events where the actor touches the ball; for other types (pressure, block, foul, dribbled past) the ball is unknown. [PROPOSED review edit]
- **Why:** the freeze frame has neither time nor ball, and a pressure's location is the presser, not the ball.
- **Consequence:** an approximation for "ahead of the ball" patterns on StatsBomb (P01).
- **Status:** confirmed by Kevin; team not yet confirmed. Ball entry to verify when `data/` is restored. Confirmed by freeze.

### D-027: Unseen players: a condition is true, false or unknown by trying every placement (1.5)
- **Decision:** the unseen players of a team are those on the pitch (1.3) but not listed in the frame. A condition is true if it holds for every way of placing them outside `seen`, false if for none, and unknown otherwise. Conditions combine with three-valued AND, OR and NOT. Counts and order measures are computed as a lowest and highest possible value. A missing frame means `seen` is empty.
- **Why / forced by:** P08, P09, P16, P17, P19 and P24 all say that players outside the visible area make the answer unknown or a range.
- **Rejected:** unknown whenever the region touches outside `seen`; guessing where unseen players are.
- **Cost:** can give unknown where the exact answer is definite (shared unseen players across conditions). A true or false is only as good as the two points below.
- **Assumption, not verified:** the 360 list is complete inside the visible area. It cannot be checked without tracking for the same match.
- **Interpreter limit:** unseen players are tried on a 1 m grid, so an off-camera strip thinner than 1 m can be missed.
- **Status:** confirmed by Kevin; team not yet confirmed. Confirmed by freeze.

### D-028: Possession is defined by the language from controlling events (1.8)
- **Decision:** a possession starts at the first controlling event (pass, cross, shot, carry, set-piece restart, recovery) by a team that did not hold the ball, continues through non-controlling events, and ends before the other team's next controlling event or at the end of the period. Dead-ball stops do not end it. The provider's possession is kept as an optional extra for diagnosis.
- **Why / forced by:** P02 must be rebuilt from raw primitives; IDSSE and Metrica have no usable possession label.
- **Rejected:** the provider's possession as the definition.
- **To hand-check:** shots, clearances, keeper saves.
- **[PROPOSED review edit]** A possession is open until the other team's next controlling event or the period end; its `end` is `[start, end)` with `end` that event's time. Rules that need the holder or start work while it is open; rules that need the end (P08) are evaluated when it closes, so offline and streaming runs agree and a streaming run reports them at the close.
- **Status:** proposed, to be approved. Confirmed by freeze.

### D-029: Patterns do not reset on possession change; scoping is opt-in (1.8)
- **Decision:** `within possession` confines matched events to one possession. Without it, a pattern may cross changes.
- **Why / forced by:** P01 and P02 cross a change by design; P10, P11, P13, P20, P32 ask for the scope.
- **Rejected:** reset on every change; never scoping.
- **Status:** proposed, to be approved. Confirmed by freeze.

### D-030: Zones are named canonical regions seen from a stated role (1.9)
- **Decision:** a zone is written `Name@R` (`@US` default). `@OPP` mirrors x and y. The library has thirds, halves and lateral thirds with placeholder numbers, and the author can define polygons.
- **Why / forced by:** P01 (`LeftBuildupThird` on an opponent pass), P03, P11, P12, P16, P22.
- **Rejected:** names fixed to the `US` view; a view chosen silently from the event's team.
- **Status:** confirmed by Kevin; team not yet confirmed. Numbers to review. Confirmed by freeze.

### D-031: An interval is a half-open stretch inside one period; state gives definite and possible intervals (1.10)
- **Decision:** `Interval = (period, start, end)`, half-open `[start, end)` [PROPOSED review edit]. A condition evaluated per frame gives definite intervals (true frames) and possible intervals (true or unknown frames). "Throughout" is true, false or unknown by the frames in it.
- **Why / forced by:** P05, P08, P14, P28 and the program document's interval semantics.
- **Rejected:** closed ends. A frame holds over `[t_k, t_k + 0.04 s)` (1.7), so a closed interval drops the last 0.04 s, puts an event between two frames outside a true interval, and makes `meets` fail for consecutive runs.
- **Open:** negation over intervals, repetition.
- **Status:** confirmed by Kevin; team not yet confirmed. Confirmed by freeze.

### D-032: A PlayerSet is the listed players plus a count of unseen players (1.11)
- **Decision:** `PlayerSet = { listed, unseen, seen }` (`seen` added in review, so region tests can use 1.5), made by evaluating `players(R, t)` against the frame at `t`. Counts, quantifiers and order operations follow D-027.
- **Why / forced by:** P01, P08, P09, P23, P30.
- **Rejected:** a plain list of listed players.
- **Status:** proposed, to be approved. Confirmed by freeze.

### D-033: One match per ending event, definite first, then covering the most time (section 4)
- **Decision:** when several matches end at the same event, only one is returned: a true match is preferred to an unknown one, and among those of the same truth value the one that starts earliest. [PROPOSED review edit] Ties on start are broken by the lowest `seq` for each step in order. A repeated step binds every event of that step inside the match. Matches that share a start event are reported once, so two regains in a row do not report one play twice; which one is kept is in 4.6 (D-069). [PROPOSED review edit]
- **Why / forced by:** P01. Four build-up passes should give one match, not one each for the last 2, 3 and 4. A longer match that is only unknown must not hide a shorter definite one (1.5).
- **Rejected:** returning every combination (the same play reported many times); "longest" without regard to truth value.
- **Open:** defined in 4.6 [PROPOSED, to be approved].
- **Status:** proposed by Kieran, to be approved. The truth-value preference, tie rule and share-a-start rule are new. Confirmed by freeze.

### D-034: Other events may fall between steps, and steps may overlap when written so (section 4)
- **Decision:** a sequence does not require its events to be adjacent. A step may be placed to overlap an earlier one (P01: presses during the build-up, before the back-pass). All steps stay within one period (D-005).
- **Why / forced by:** P01. Pressing often starts while the opponent is still building up.
- **Rejected:** steps must be adjacent; steps must be strictly one after another.
- **Open:** how overlap is written (section 3).
- **Status:** proposed by Kieran, to be approved. Confirmed by freeze.

### D-035: Measures carry units (2.2)
- **Decision:** `Distance`, `Duration`, `Speed` and `Angle` are separate types from `Number`.
- **Why / forced by:** queries write `8s` (P01), `5s` (P02) and `18 yards` (P03); mixing them is a mistake that should be caught.
- **Rejected:** plain numbers everywhere (mistakes run silently).
- **Status:** proposed by Kieran, to be approved. Approved by Kevin. Confirmed by freeze.

### D-036: A repeated step binds a list (2.4)
- **Decision:** the author must say which element is meant (`first`, `last`, `ALL`, `ANY`).
- **Why / forced by:** P01 (`b{2,}`).
- **Rejected:** `b.location` as shorthand (unclear whether it means all, any or the first).
- **Status:** proposed by Kieran, to be approved. Approved by Kevin. Confirmed by freeze.

### D-037: Authors can define named expressions (2.6)
- **Decision:** `DEFINE` names an expression; no self-reference.
- **Why / forced by:** P19, P21, P22, P24 reuse calculations.
- **Rejected:** writing every expression in full.
- **Status:** proposed by Kieran, to be approved. Approved by Kevin. Confirmed by freeze.

### D-038: The player with the ball in a tracking frame (2.5)
- **Decision:** the nearest player of the team in possession, if within `carrier_radius` of the ball; otherwise none.
- **Why / forced by:** P05 ("engage with an opponent who has the ball").
- **Rejected:** nearest player of either team (a close defender could count, and it could disagree with possession).
- **Status:** proposed by Kieran, to be approved. `carrier_radius` defaults to 2 m, which is our number. Approved by Kevin with modification. Confirmed by freeze.

### D-039: A side variable runs a pattern for each side (2.5)
- **Decision:** `FOR s IN {Left, Right}` with `opposite(s)`. `s` has its own type, `Side`, which can stand in for a `Zone`.
- **Why / forced by:** P04 (side to side and back, starting on either side).
- **Rejected:** writing the pattern twice with `OR`.
- **Status:** proposed by Kieran, to be approved. Approved by Kevin with modification. Confirmed by freeze.

### D-040: Pitch size is a per-match value (1.1, 1.6, 1.9)
- **Decision:** `Match.pitch = {L, W}` in metres. IDSSE gives it (`PitchX`, `PitchY`); StatsBomb and Metrica do not, so 105 x 68 is assumed. Canonical coordinates run from -L/2 to +L/2 and -W/2 to +W/2. Library zones are fractions of `L` and `W`; literal distances in queries stay in metres.
- **Why / forced by:** real pitches vary and IDSSE reports the true size. Fixing 105 x 68 would put zone edges and every metre distance slightly wrong on a different pitch.
- **Rejected:** fixing 105 x 68 everywhere (wrong where the size is known); scaling query distances with the pitch (a "15m" press radius should not change by stadium).
- **Cost:** on StatsBomb and Metrica the size stays an assumption (Metrica: speed thresholds in m/s inherit it).
- **Status:** proposed, review edit, to be approved. Confirmed by freeze.

### D-041: Time across periods is none (2.2)
- **Decision:** `Instant - Instant` across two periods gives none, so a condition on it is false.
- **Why / forced by:** game-clock time restarts each period (1.7), so the gap has no meaning. The period is data, so the query cannot be rejected before it runs.
- **Rejected:** a type error (the period is not known before the query runs); counting time across the break.
- **Status:** proposed by Kevin in type system review. Open to team changes. Confirmed by freeze.

### D-042: Arithmetic on a range gives a range (2.3)
- **Decision:** `+`, `-`, `max`, `min` and `mean` work on each value in the range and give a range. Only a comparison gives back a `Truth` (D-027).
- **Why / forced by:** P01's count with unseen players; the count is a range (D-032), and the table must say what happens to `count(S) + 1`.
- **Rejected:** forcing a comparison straight after a count.
- **Status:** proposed by Kevin in type system review. Open to team changes. Confirmed by freeze.

### D-043: `gameclock(e)`, `ball(t)` and positions inside `WHERE` (2.5)
- **Decision:** `gameclock(e)` is the same as `e.t`. `ball(t)` is the ball's `Location` in the frame at `t`. Inside `S WHERE`, `x` and `y` are the position of the player being tested.
- **Why / forced by:** P01, whose candidate syntax uses `gameclock(r)` and `x > ball.x AT r.t`.
- **Rejected:** `AT` as a separate keyword (an instant is already an argument of `players` and `ball`).
- **Status:** proposed by Kevin in type system review. Open to team changes. Confirmed by freeze.

### D-044: Angles wrap (2.2)
- **Decision:** an `Angle` is wrapped to -180deg to 180deg after `+` or `-`; `abs` gives 0deg to 180deg.
- **Why / forced by:** no corpus pattern needs it yet. Kept so that `angle_from_straight_back` and `45deg` (D-035) have a defined meaning when an angle is added or compared. To confirm with Kieran which pattern they were for.
- **Rejected:** angles from 0deg to 360deg (350deg versus 10deg looks far apart).
- **Status:** proposed by Kevin in type system review. Open to team changes. Confirmed by freeze.

### D-045: Arguments of a `DEFINE` are checked at each call, not declared (2.6)
- **Decision:** arguments are written as names only. Each call is checked by typing the body with the types of that call's arguments; a call that does not fit is rejected, and the error is reported at the call.
- **Why / forced by:** D-035 catches unit mistakes, so helpers must still be checked. No query writes a type, and 3.2 has no syntax for one.
- **Rejected:** declared types (the earlier decision: more to write, and every definition would change); no check at all.
- **Status:** changed by Kevin; to be approved by Kieran. The checker does not do this yet: it treats every argument as fitting anything. Confirmed by freeze.

### D-046: Syntax follows the corpus and the semantics, not English sentence shape (3)
- **Decision:** section 3 is split into 3.1 abstract syntax (the constructs) and 3.2 concrete syntax (how they are typed). Section 4 gives meaning to 3.1 only.
- **Why / forced by:** the professor's advice that only the abstract syntax is the contribution and concrete syntax can change; feedback item 6 (a shared core AST).
- **Rejected:** one grammar that mixes the two.
- **Status:** proposed by Kieran, to be approved. Confirmed by freeze.

### D-047: Steps happen in the order written; AFTER and BEFORE override (3.2)
- **Decision:** step `n + 1` follows step `n` by default. `AFTER x` and `BEFORE y` replace that for one step.
- **Why / forced by:** nearly every pattern is a sequence; P01's presses overlap the build-up, so they need the override.
- **Rejected:** no default order (every step would need an `AFTER`).
- **Status:** proposed by Kieran, to be approved. What "follows" compares exactly (start, end) is open for section 4. Confirmed by freeze.

### D-048: Tests on one event go in the step; tests across steps go in WHERE (3.2)
- **Decision:** `b : pass(team = OPP, location IN LeftBuildupThird@OPP)` for one event; `WHERE gameclock(r) - gameclock(bp) <= 8s` for several.
- **Why:** a step line says what it is on its own.
- **Rejected:** every condition in `WHERE`.
- **Status:** proposed by Kieran, to be approved. Confirmed by freeze.

### D-049: Repetition is `+`, `*` or `{n,}` (3.1, 3.2)
- **Decision:** a step has a minimum count and no maximum. `+` is `{1,}` and `*` is `{0,}`.
- **Why / forced by:** all repetition in P01 to P24 uses these three.
- **Rejected:** `{n}` and `{n,m}` (no pattern needs them; they can be added later).
- **Status:** proposed by Kieran, to be approved. Confirmed by freeze.

### D-050: "No such event" has one form: NOT EXISTS ... BETWEEN (3.1, 3.2)
- **Decision:** `NOT EXISTS x : type(test) BETWEEN a AND b`. P05's `NOT within 10s after restart(...)` becomes `BETWEEN r - 10s AND r`.
- **Why / forced by:** P05, P13, P17, P20 each wrote it a different way.
- **Rejected:** several spellings.
- **Status:** proposed by Kieran, to be approved. Negation over intervals (1.10) is still open. Confirmed by freeze.

### D-051: Three quantifiers: count, EXISTS, ALL (3.1, 2.4)
- **Decision:** `count(set) op n`, `EXISTS x IN set WHERE ...`, `ALL x IN set WHERE ...`. `ANY` is dropped (same as `EXISTS`); 2.4 updated.
- **Why:** these cover "at least three", "some", "every" and "none" (`count = 0`).
- **Status:** proposed by Kieran, to be approved. Confirmed by freeze.

### D-052: Aggregates are max, min, mean, lowest(n), highest(n) (3.1); `sum` added by D-063
- **Decision:** no `sum`.
- **Why:** the drafts use these five; `mean` needs no `sum` written by the author.
- **Rejected:** `sum` for now (add if a pattern needs a total).
- **Status:** proposed by Kieran, to be approved. Confirmed by freeze.

### D-053: One shape for helpers; the core language has only data-level built-ins (3.1, 3.2)
- **Decision:** `DEFINE name(inputs) AS expression;` for every helper. `AS STATE test FOR >= d [BRIDGE g]` for things that hold over time; `BRIDGE` is optional. Built-ins are only what the data model defines (see 3.1); tactical helpers live in `queries/lib/`.
- **Why:** the frozen core stays small; tactical definitions can change after the freeze.
- **Rejected:** a separate keyword per helper kind; putting `regain`, `last_line` and the like in the core.
- **Status:** proposed by Kieran, to be approved. The numbers in `lib/runs.pql` (5.5 m/s, 1 s, 0.2 s) are our choices. Confirmed by freeze.

### D-054: Possession scoping and side variables are optional header parts (3.2)
- **Decision:** `PATTERN name ON match M [WITHIN POSSESSION] [FOR var IN {...}]`. No clause means the pattern may cross a possession change (D-029).
- **Why / forced by:** P01 and P02 cross changes; P18, P20 and P23 do not; P04 needs both sides.
- **Rejected:** scoping by default.
- **Status:** proposed by Kieran, to be approved. Confirmed by freeze.

### D-055: A pattern returns a clip, an instant, or named steps (3.1)
- **Decision:** `clip(a, b)`, `instant(t)`, or one or more step names. Every match also carries its truth value and its bindings.
- **Why:** the forms the drafts use.
- **Status:** proposed by Kieran, to be approved. Confirmed by freeze.

### D-056: A step's parts are `.t`, `.first`, `.last`, `.start`, `.end`, `next`, `prev` (3.1)
- **Decision:** nothing else (no `b[3]`).
- **Why:** the drafts need nothing more.
- **Status:** proposed by Kieran, to be approved. Confirmed by freeze.

### D-057: The next step follows the last event of a repeated step (4.2)
- **Decision:** after a repeated step, the next step must come after the final event of the list in the total order.
- **Why / forced by:** P01 "presses, then regain".
- **Rejected:** after the first event (repetitions could overlap the next step; AFTER/BEFORE already cover deliberate overlap).
- **Status:** confirmed by Kieran in session and by Kevin; rest of the team not yet confirmed. Confirmed by freeze.

### D-058: On a repeated step, AFTER constrains its first event and BEFORE its last (4.2)
- **Decision:** `AFTER x` means the first event of the list is after `x`; `BEFORE y` means the last event is before `y`.
- **Why / forced by:** P01 presses start during the build-up and end before the back-pass. Closes the open point in 3.
- **Rejected:** comparing every event (stricter, no pattern needs it).
- **Status:** confirmed by Kieran in session and by Kevin; rest of the team not yet confirmed. Confirmed by freeze.

### D-059: Unknown frames are never bridged and never break a possible interval (4.5)
- **Decision:** `BRIDGE g` closes only gaps of false frames. Unknown frames stay inside the possible interval and never inside a definite one.
- **Why:** keeps a definite answer from depending on missing data. Closes the open point in 3 and 1.10.
- **Rejected:** treating unknown as false (loses possible matches); as true (gives a wrong definite).
- **Status:** confirmed by Kieran in session and by Kevin; rest of the team not yet confirmed. Confirmed by freeze.

### D-060: A player stands for its position where a Location is expected (2.5)
- **Decision:** `distance(f, carrier(t))` is allowed: a `Player` or a member of a `PlayerSet` is used as its position at that frame, as an event stands for its instant.
- **Why / forced by:** P05 "within 5 m of the ball carrier". Without it a tracked player had no way to give a position.
- **Rejected:** a separate `position(p, t)` function (more to write for the same meaning); using the ball's position instead of the carrier's (changes the pattern).
- **Status:** confirmed by Kieran in session and by Kevin as a type-rule extension before the freeze; rest of the team not yet confirmed. Confirmed by freeze.

### D-061: `position(p, t)` gives a named player's position at an instant (2.5)
- **Decision:** a new built-in, tracking data only, like `speed` and `velocity`. On 360 data it is unknown, since frames do not identify players (1.3).
- **Why / forced by:** P14, P15, P25 and P29 test where a specific player is at the start or end of a run. A `Player` had no position, and picking one out of a `PlayerSet` does not work for a named player.
- **Rejected:** leaving it out (the four patterns lose their core test).
- **Status:** confirmed by Kieran in session and by Kevin; rest of the team not yet confirmed. Confirmed by freeze.

### D-062: `lowest_line` and `highest_line` find the lines a team forms (2.5)
- **Decision:** `lowest_line(n, gap, min, x OF S)` sorts the x values of `S`, joins values whose neighbours are less than `gap` apart into a line, keeps lines of at least `min` players, and gives the mean x of the n-th line counted from the lowest x. `highest_line` counts from the highest x. If there are fewer than n lines it gives none. With unseen players it follows the range rule (D-027), like `lowest` and `highest`.
- **Why / forced by:** P25-P30 are written in terms of the opposition's unit lines ("in front of the first unit line", "behind the final unit"). FIFA does not publish its method, so `gap` and `min` are placeholders (5 m, 2) kept in `queries/lib/units.pql`.
- **Rejected:** fixed-size lines such as "the 4 deepest players" (cuts through real lines in a back five or a stretched team); a general `CLUSTER` returning a list of lines (needs a new set-of-numbers type; the two aggregates cover every use in the corpus). P27 checks lines 1 to 4 one by one, because 3.2 cannot loop over lines.
- **Status:** confirmed by Kieran in session and by Kevin; rest of the team not yet confirmed. Confirmed by freeze.

### D-063: `sum(measure OF set)` is an aggregate (3.1, 2.5)
- **Decision:** `sum` works like `max`, `min` and `mean`, over a `PlayerSet` or a list of events. With unseen players it gives a range (D-027).
- **Why / forced by:** P03 divides the forward gain of a possession by the total distance the ball travelled. D-052 left `sum` out "until a pattern needs a total"; P03 does.
- **Rejected:** built-ins `forward_gain(s)` and `ball_travel(s)` (one-off helpers, and they hide how the numbers are made).
- **Status:** confirmed by Kieran in session and by Kevin; rest of the team not yet confirmed. Confirmed by freeze.

### D-064: A pattern is "expressed" when it is faithful, with deviations listed and a second person has checked it
- **Decision:** a corpus pattern counts toward the 90% target when all four hold:
  1. it is written in syntax 3.2 and passes `python3 -m pitchql check`;
  2. its header lists every difference from the source sentence (what was narrowed, widened or dropped, and why);
  3. none of those differences changes what the sentence is about (a pattern that needs a different idea to be written is **not expressed**, and goes on the inexpressible list with the reason);
  4. someone other than the author has read the sentence next to the query and agreed. **Proposed checkers (rotating):** Kevin checks P01-P08, Zesan P09-P16, Bashir P17-P24, Kieran P25-P32.
- **Why:** answers reviewer question 3 (`docs/feedback.md`): who decides, and how we check a query is faithful. Running on data is not part of the test, because tracking queries cannot run until the loaders exist, and the exit criterion is expressibility.
- **Rejected:** exact meaning only (any trim counts against us, so a reasonable query drops out); "it parses" (proves nothing about faithfulness).
- **Judgement call to flag:** where a deviation is "small" is the checker's decision. The deviations listed in the file headers (for example P13's penalty case, P31's receipt as the pass end, P15's ball instead of last carrier) are what the checker reads.
- **Status:** the rule is confirmed by Kieran in session and by Kevin; the checker rotation is agreed by Kevin (who checks P01-P08); rest of the team not yet agreed. Confirmed by freeze.

### D-065: Three tracking demonstrations: P14, P22 and P25
- **Decision:** the tracking part of the evaluation runs three patterns on IDSSE and Metrica data: **P14** (run in behind: a run state, a possession, and a player's position against the last line), **P22** (horizontal compactness: team-wide shape states one after another) and **P25** (movement to receive in front of the first unit line: a movement state, then a receipt, against `lowest_line`). The other tracking patterns (P05, P15, P18, P21, P26, P28, P29, P30) stay in the corpus and are judged on expressibility (D-064), not run.
- **Why:** between them they show the three ways events meet state: a state inside a possession (P14), states in sequence with no event (P22), and a state followed by an event (P25). Tracking patterns have no labels to score against, so each is checked by hand on a sampled match.
- **Rejected:** running all ten (no time, and no extra evidence); only one run pattern (shows nothing about team shape or lines).
- **Cost to know about:** the interpreter does not run possession steps (P14) or tracking at all yet. That work is Zesan's (interpreter) and Bashir's (loaders) on Dec 13-14.
- **Status:** the choice of tests is confirmed by Kieran in session and by Kevin; rest of the team not yet confirmed. Confirmed by freeze.

### D-066: Baselines: six patterns written in full, the rest argued in a table
- **Decision:** P01, P03, P05, P09, P13 and P27 are written in pandas, MATCH_RECOGNIZE and FlinkCEP, with lines and tokens counted against the PitchQL query. For the other 26 patterns a table says, for each baseline, whether it can express the pattern and which construct decides it.
- **Why:** answers reviewer question 5. Real length numbers need real code, and 96 programs do not fit in the time left. The six cover repetition, negation, set counts, totals, state over time and lines.
- **Rejected:** all 96 written (no time, and no engine here to run SQL or Flink); all on paper (no length numbers, and an inexpressibility claim with no attempt behind it).
- **Status:** confirmed by Kieran in session and by Kevin; rest of the team not yet confirmed (Bashir owns the baselines). Confirmed by freeze.

### D-067: State, possession and player steps (3.1, 4.5)
- **Decision:** a state step binds its whole interval (true for a definite one, unknown for a possible one with no definite part). State, possession and player steps have no default order, cannot repeat, and take no `AFTER` or `BEFORE`; time relations between them go in `WHERE`.
- **Why / forced by:** P05, P14, P21, P22 and P29 read `.start` and `.end`; P14's `beyond_line` overlaps its run and P28's receipt falls inside one, so "after the step written before" would break them. P21 and P22 had relied on written order and now say `>=` in `WHERE`.
- **Rejected:** a state step is an instant, the start of its interval (the earlier text of 4.5); ordering state steps as written.
- **Status:** proposed by Kevin, to be approved by Kieran. Confirmed by freeze.

### D-068: Authors define zones as a condition on x and y (1.9, 3)
- **Decision:** `ZONE name AS condition;`, using `x`, `y`, literals, `<=`, `>=`, `AND` and `OR`. Fixed metres in the `US` view, mirrored by `@OPP`.
- **Why / forced by:** 1.9 promised author zones with no way to write one; P10, P12 and P16 repeated the same limits inline.
- **Rejected:** shape keywords such as `rect(...)` and `polygon(...)` (a new form for each shape); strict `<` and `>` (the boundary would fall outside the zone).
- **Status:** proposed by Kevin, to be approved by Kieran. Confirmed by freeze.

### D-069: Match selection and repeated steps, from the Section 4 review (4.2, 4.4, 4.6, 4.7)
- **Decision:** (a) a repeated last step under `WITHIN POSSESSION` takes every qualifying event to the end of the possession; (b) from one start event, a true match is kept before an unknown one; (c) an unknown list member affects only the conditions that depend on it; (d) a negation window is cut at its period, not unknown beyond it; (e) a step follows every earlier step, not only the previous one; (f) a repeated first step must have something to end it.
- **Why / forced by:** (a) P03 took only the first carry, P08's `ALL` held over an empty list and P11 counted no passes. (b) An unknown match hid a later true one. (c) One unseen event made the whole match unknown. (d) Nothing is played outside a period. (e) The text and the interpreter disagreed.
- **Rejected:** longest list that satisfies `WHERE` (still ignores later events that break it); reporting both the unknown and the true match (one play twice).
- **Cost:** a streaming run may replace an unknown match with a true one (4.7).
- **Status:** proposed by Kevin, to be approved by Kieran. Confirmed by freeze.
