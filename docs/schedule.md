# Schedule (draft)

## Dec 6-8
- **Everyone:** approve data model decisions (signed off Dec 18); data is StatsBomb, Metrica and IDSSE
- **Everyone:** write corpus patterns in rough syntax (Kieran P01-P08, Kevin P09-P16, Zesan P17-P24, Bashir P25-P32)
- **Kieran:** type system (reject nonsense like `location <= 8s`)
- **Kevin:** review type system; pull StatsBomb labels (e.g. `counterpress: true`) as the answer key
- **Zesan:** load events and 360 frames

## Dec 9-10
- **Kieran:** grammar (what queries are legal to write)
- **Kevin:** review grammar
- **Kieran, Kevin:** pick the 2-3 tracking tests; agree what counts as a pattern being "expressed" and who checks it
- **Zesan:** start parser (query text to structure) and evaluator
- **Bashir (light):** load Metrica and IDSSE

## Dec 11-12
- **Kieran:** meaning of simultaneous events, order, repetition, negation, time windows, possession, "regain"
- **Kevin:** review Kieran's semantics; write meaning of true / false / unknown (e.g. player off camera), zones and geometry, state that lasts over time, when "ahead of the ball" is measured
- **Zesan:** parser and evaluator (run query on events and 360 frames)
- **Bashir:** sample patterns in pandas, SQL `MATCH_RECOGNIZE` and FlinkCEP
- **Everyone:** update your 8 patterns to the final syntax; at least 29 of 32 must work
- **Dec 12: freeze semantics and grammar**

## Dec 13-14
- **Kieran:** press-trap by hand, offline, plus offline compilation design
- **Kevin:** press-trap by hand, streaming, plus streaming compilation design
- **Zesan:** finish interpreter, run press-trap on it
- **Bashir:** build tracking tests (e.g. faster than 7 m/s for 1 s); collect holdout patterns from published papers and match analysis

## Dec 15-16
- **Kieran:** write up introduction, related work, semantics and coverage of the 32 patterns
- **Kevin:** score results against labels and explain disagreements; hand-check tracking results; write up press-trap and compilation designs
- **Zesan:** compare competing published definitions (e.g. "cross"); write up interpreter
- **Bashir:** test holdout patterns (once); compare length (lines, tokens) and limits against pandas, SQL, FlinkCEP; write up evaluation
- **Backlog (only if core work is done), Bashir:** viewer with animation, step-through and visible-area window

## Dec 17
- **Everyone:** merge writeup, fix gaps
- **Everyone:** answer reviewer feedback (`feedback.md`); explain any changes from the proposal (viewer moved to backlog on prof's advice, IDSSE added)
- **Everyone:** README to run the code, data attribution

## Dec 18
- **Everyone:** submit
