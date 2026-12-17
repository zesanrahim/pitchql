# Response to reviewer feedback and changes from the proposal

Per-question status is tracked in `docs/feedback.md`. This page gives the short answers and lists what changed from the proposal and why.

## Answers to the eight questions

1. **Unseen players in a count (P01).** A count over a 360 frame is a range: the lower bound is the players listed, the upper bound adds unseen players who could be there. "At least k" is true if the lower bound reaches k, false if the upper bound is below k, unknown in between. See `docs/semantics.md` 1.5 and D-027, tested in `tests/test_interpreter.py`.
2. **Freeze date and holdout.** Freeze is Dec 12. Holdout patterns are gathered after it from published papers and match analysis, and tested once (`docs/schedule.md`).
3. **Who decides a pattern is "expressed".** D-064: it parses, its header lists every deviation from the source sentence, no deviation changes what the sentence is about, and a second person agrees. Checkers rotate (Kevin P01-P08, Zesan P09-P16, Bashir P17-P24, Kieran P25-P32). Kevin has agreed; the others have not yet confirmed.
4. **Tracking predicates.** D-065: P14, P22 and P25, run on IDSSE and Metrica. They cover a state inside a possession, states in sequence, and a state followed by an event (semantics 1.10, 4.5). Confirmed by Kieran and Kevin; Zesan and Bashir not yet.
5. **Baselines.** D-066: six patterns (P01, P03, P05, P09, P13, P27) are written in full in pandas, MATCH_RECOGNIZE and FlinkCEP. The other 26 are argued in a table. Bashir has not yet confirmed.
6. **Shared grammar/AST with Kevin Ngeleka and P3-c by mid-November.** We did not do this. We have not shared our grammar with P3-c or agreed one with them, and the date has passed. Our grammar (semantics 3.2) is frozen as our own.
7. **Viewer as a stretch goal.** Done. See below.
8. **Provider-flag (Tier A) experiment shared with P3-c.** We did not do this. We have not coordinated with the P3-c team, so any Tier A run here is ours alone and not shared with them.

## Changes from the proposal

### The animation viewer moved to the backlog
- **Proposal:** a 2-D overhead viewer with step-through controls and a visible-area window was deliverable 3.
- **Now:** backlog, owned by Bashir, done only if the core work is finished (`docs/schedule.md`, Dec 15-16). `CLAUDE.md` goal 3 is marked the same way.
- **Why:** on the professor's advice, and matching reviewer question 7. The semantics, interpreter and evaluation need the time. The written semantics, the interpreter and the press-trap are the exit criteria in the program document; the viewer is not.
- **Effect:** the semantics note that tied cases would be "revisited in the viewer" (1.7) now means checking them by hand on sampled matches.

### IDSSE added as a second tracking source
- **Proposal:** tracking predicates on Metrica only.
- **Now:** both IDSSE and Metrica (D-001, D-007). StatsBomb stays the source of events, 360 frames and labels and is never mixed with tracking.
- **Why:** IDSSE has all players tracked (no unseen players), named matches, its own synced events, and seven matches for a holdout. Metrica has clean timing (events carry frame numbers). Two sources show the language does not depend on one provider's format. The program document names IDSSE as the default independent ground truth.
- **Costs:**
  - A second mapping for events and tracking, plus coordinate flips (semantics 1.6).
  - About 400 MB of XML tracking per match.
  - IDSSE event times are late and noisy (about 0.45 s early on the sample; 4 m or more of error for patterns that read tracking at an event's time, 1.7).
  - IDSSE has no Pressure, Carry, Ball Receipt or Dribble events, so these are derived from tracking (D-019).
- **Caveat:** D-001 is still marked proposed. Zesan and Bashir have not confirmed it.

### Other changes
- **Corpus:** 32 patterns (`corpus/corpus_2.yaml` v0.3.0, P01-P32), down from 44 in the first corpus. The proposal planned 30-35, at the low end of the program's 30-50.
- **Tracking patterns have no labels.** Only 7 of the 32 corpus patterns (P02, P03, P06, P07, P19, P20, P32) have a StatsBomb label and can be scored against it; P06 and P32 agree with their labels by construction, so 5 are informative (`docs/scoring.md`). The "about 11 of 44" in our proposal was counted on the earlier 44-pattern corpus. Tracking patterns are checked by hand on sampled matches.
- **Speed is computed from positions,** not taken from IDSSE's own speed field, so both sources mean the same and the check stays independent (D-025).
