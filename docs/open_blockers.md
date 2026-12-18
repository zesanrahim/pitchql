# Open blockers before submission (Dec 18)

Agreed by the team. Nothing here stops us submitting. Each item has a possible fix, and **none of the fixes is done yet**. A sixth item, team sign-off of the decisions, is done (Dec 18 edits to `docs/semantics.md`, `docs/feedback.md`, `docs/response_to_reviewers.md`, `docs/schedule.md`, `CLAUDE.md`).

Two rules limit what we may change:
- **Independence rule (D-020, `docs/scoring.md`).** Queries never read the labels, and no query is changed to fit its label.
- **Holdout protocol (`docs/holdout_protocol.md`).** Each holdout query is written once and not edited after its run. The holdout is evaluated once.

## 1. P39 crashes on IDSSE
- **Problem:** the interpreter raises a `TypeError` in `set_of` (a player set with no value) when P39 runs on IDSSE, one team only. It was not fixed or rerun (`docs/holdout_results.md`).
- **Possible fix:** find which player set has no value and make it an empty or unknown set. Add a test. Rerun only the P39 IDSSE job and record it as a bug fix. The query is not edited, so the holdout rule holds.

## 2. Holdout queries written wrongly (5 of 8 faithful)
- **Problem:** three queries do not match their sentences. These are errors in our queries, not limits of the language.
  - P33 reads "sustained pressure" as at least two pressures. The paper defines it as at least half of the passes pressured.
  - P34 returns a loss with no opponent pass in the window (0 of 0 satisfies "at least half").
  - P35 reads "concession of territory" as any opponent event in our final third, not ground lost relative to where the ball was lost.
- **Possible fix:** keep the 5 of 8 result as the headline, because the protocol forbids editing after the run. Write corrected P33-P35 as separate files, label them post-hoc revisions, and say they are not a second holdout. Add a guard to P34 for the empty case. Give P33 and P35 the definitions their sources state.
- **Also:** P36 leaves out one of the four ways a transition ends. Decide whether to say so or fix it in the same post-hoc revision.

## 3. Weak agreement with StatsBomb's labels
- **Problem:** P02 counterpress has recall 0.45. P03 counterattack has precision 0.08. P19 through ball has precision 0.04 for definite answers. P07 and P20 have small misses. The fixes are listed in `docs/scoring.md`, "What to do with it". None was done or re-scored.
- **Possible fix:** rewrite from the definitions, not from the labels (independence rule):
  - P02: one match per pressing action, with tackles only. The variant outside the repo gets recall 0.77.
  - P03: report it as "a fast direct attack". Do not claim it reproduces `From Counter`.
  - P19: keep it, and state that on 360 data it is mostly unknown.
  - P07: `>` vs `>=` at 34 m, only after checking the source sentence.
  - P20: require the shot to follow within a few seconds, or the ball to stay with the receiver.
  - Log every rewrite with before and after scores. Keep the original numbers in the report.

## 4. Tracking queries
- **Problem:**
  - P28 returns nothing because our own 0.5 s limit is a placeholder. The closest case is 0.84 s, and at 1 s it would return 2 answers.
  - P29 and P21 are also empty on Metrica.
  - On IDSSE, 5 of 11 P22 answers are disputed by the provider's possession flags. Cause 1: our own `OtherBallAction` touches are ignored. Cause 2: tackles with `PossessionChange="false"` count as regains. Cause 3: the provider flag lags the event.
  - Most other tracking queries were never run on IDSSE.
  - The `has_ball` and possession parts of P05, P15 and P21 were not hand-checked.
- **Possible fix:**
  - P28: choose a justified limit, or report it as empty.
  - P29 and P21: report why they are empty.
  - IDSSE P22: change the loader so our own touches count as controlling events. Decide, as a team, whether to use `PossessionChange` (it is a provider label, so it needs a decision under D-019).
  - Run the other tracking queries on IDSSE if time allows.
  - If time runs short, state these gaps in the writeup.

## Also for the writeup
- There is no report file yet.
- The baselines for 26 of the 32 patterns are a table of our judgement, not tested code (`baselines/COVERAGE.md`).
- Reviewer questions 6 and 8 were not done (no coordination with P3-c). This is already stated in `docs/response_to_reviewers.md`.
