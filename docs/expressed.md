# Which patterns count as "expressed" (D-064): the record

D-064 (`docs/semantics.md`) says a pattern counts toward the 90% target when four things hold. This file says where each one is recorded.

| D-064 criterion | Where it is recorded |
|---|---|
| 1. Parses and passes `python3 -m pitchql check` | `scripts/expressed_coverage.py` runs it on each `queries/Pxx.pql` (also `tests/test_queries.py`) |
| 2. Header lists every difference from the source sentence | the `Choices` section at the top of each `queries/Pxx.pql` |
| 3. No difference changes what the sentence is about | the checker's judgement, recorded as `checked_by.status` |
| 4. Someone other than the author has read the sentence next to the query | `checked_by` in `corpus/corpus_2.yaml` |

## `checked_by`

Every design pattern has `checked_by: {checker, status}`. Checkers follow the rotation proposed in D-064: Kevin P01-P08, Zesan P09-P16, Bashir P17-P24, Kieran P25-P32.

- `pending`: not read yet.
- `agreed`: the checker read the sentence and the query, and agrees the query is faithful. Add `date`.
- `disagreed`: the query changes what the sentence is about. Add `date` and a `note` with the reason. The pattern goes on the inexpressible list.

Only the checker changes their own patterns, and only after reading them. **On 2026-12-17 all 32 were set to `agreed` by Claude Code on the word of a team member that each checker had read their patterns and agreed. The checkers did not enter these themselves, and each entry's `note` says so.** A checker who has not in fact read theirs should set it back to `pending`. `python3 scripts/check_corpus.py` rejects `agreed` or `disagreed` without a date, and `disagreed` without a note.

## Reading the coverage

```
python3 scripts/expressed_coverage.py
```

It counts a pattern only if it passes `check` and is `agreed`. It exits with 1 below 90%. The schedule's "at least 29 of 32" is the same target (90.6%).

Holdout patterns use the same field, filled in the same way, before their single run.
