# Holdout evaluation protocol (P33-P40)

Written on 2026-12-17, before any holdout query was written or run. Follows the proposal (section 9: "run the evaluation on our holdout set once", reported separately from the design set) and the program document's exit criteria.

## What counts as "expressed"
D-064 (`docs/semantics.md`): the query passes `python3 -m pitchql check`; its header lists every deviation from the source sentence; none of those deviations changes what the sentence is about; and people other than the author have read the sentence next to the query and agreed (the team agreed to read all queries). A pattern that fails any of these goes on the inexpressible list, with the reason.

## How the queries are written
- All eight are written from the corpus sentence and paraphrase only, in the frozen grammar (syntax 3.2). The semantics and grammar are not changed.
- Each query is written once. The checker is used only to find syntax errors. A syntax fix is allowed and is logged with the reason. No edit is made after a query has been run.

## Where they are run
Each pattern is run once on every source that has the fields it needs: StatsBomb events and 360 frames, Metrica, IDSSE. A pattern that cannot run on a source is reported with the reason (for example, derived pressure events on a tracking source). The runs together are the one evaluation run. Nothing is tuned between them.

## What is reported
For each pattern: expressed or not (with the reason if not), the deviations listed in the header, and the matches found per source with true and unknown counts kept separate. No percentage is given, because there are eight patterns; the paper states counts ("k of 8") and explains each miss.

## Stated limits
- Eight patterns from six sources (three from one paper), chosen by us. A convenience sample.
- Seven come from published papers and one (P40, high turnover) from an online data-analysis article. The proposal also mentions match-analysis writing; no sentence from a report on a single match was found, and P40 is the closest. Opta also supplied design patterns (P10-P12), from its definitions page rather than this article.
- No labels exist for these patterns, so they are not scored for precision and recall.
- Baseline comparisons (MATCH_RECOGNIZE, FlinkCEP, pandas) cover the design set only (D-066).
