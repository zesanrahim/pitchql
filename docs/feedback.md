# Reviewer feedback to address

Short answers and the list of changes from the proposal: `docs/response_to_reviewers.md`.

Feedback on our proposal. Tick when answered, and note where.

| # | Area | Question | Status |
|---|---|---|---|
| 1 | Semantics | How does `count(players(US) WHERE x > ball.x) >= 3` evaluate when two attackers are outside the visible area: lower and upper bounds, or something else? (P01) | [x] Answered in `docs/semantics.md` 1.5 and D-027: count is a range (lower bound = listed players, upper = plus unseen who could be there); at least k is true if the lower bound reaches k, false if the upper bound is below k, unknown between. Tested in `tests/test_interpreter.py`. |
| 2 | Semantics | When is the semantics freeze date, and which sources will the holdout patterns come from? | [x] Freeze is Dec 12 (`docs/schedule.md`). Holdout is gathered after it from published papers and match analysis, tested once. |
| 3 | Project | Who decides a corpus pattern is "expressed", and how do we check a query is faithful to its source sentence? | [~] Rule written as D-064 (faithful, deviations listed, second person checks). Checker rotation proposed, not yet agreed. |
| 4 | Semantics | Which two or three tracking predicates will we demonstrate on Metrica, and how do they combine instantaneous events with interval-valued state? | [~] D-065: P14, P22 and P25 on IDSSE and Metrica. They cover a state inside a possession, states in sequence, and a state followed by an event (semantics 1.10, 4.5). Not yet agreed with the team. |
| 5 | Project | Will we write every corpus pattern in MATCH_RECOGNIZE, FlinkCEP and pandas, or argue expressibility on paper for some? | [~] D-066: six written in full (P01, P03, P05, P09, P13, P27), the other 26 in a table. Not yet agreed with Bashir. |
| 6 | Project | Will we agree a shared core grammar/AST with Kevin Ngeleka and the P3-c team by mid-November? (Date has passed.) | [ ] Not done: we did not work with P3-c on this. |
| 7 | Project | Can the animation viewer become a stretch goal so the semantics and interpreter get the time? | [x] Yes: viewer is backlog in `docs/schedule.md` (Bashir, only if the core work is done). |
| 8 | Project | Will we coordinate the provider-flag (Tier A) experiment with P3-c rather than run it twice? | [ ] Not done: we did not coordinate with P3-c. |
