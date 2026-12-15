# D-064 checks: P09-P16 (checker: Zesan)

D-064 says a pattern counts as **expressed** when (1) it passes `check`, (2) its header lists every difference from the source sentence, (3) none of those differences changes what the sentence is about, and (4) someone other than the author has read the sentence next to the query and agreed. Kevin wrote P09-P16. Zesan is the checker.

**Status: draft.** Claude prepared the readings below; **Zesan has not ticked anything yet.** Tick a box only after reading the sentence next to the query yourself. "Agree" means conditions 2 and 3 hold. "Change needed" means the header or the query must change first.

Conditions 1 and 2 were checked for all eight: every query passes `python3 -m pitchql check`, and every header has a "Choices" list.

| pattern | reading | suggested verdict | Zesan |
|---|---|---|---|
| P09 2-2 rest defence | faithful | agree | [ ] agree [ ] change needed |
| P10 build-up attack | faithful, with listed widenings | agree | [ ] agree [ ] change needed |
| P11 pressed sequence | depends on one reading the header itself leaves open | **decide the reading first** | [ ] agree [ ] change needed |
| P12 cross | faithful, with listed narrowings | agree | [ ] agree [ ] change needed |
| P13 set-piece attempt | drops direct shots from a restart, and the header lists only the penalty | **header change needed** | [ ] agree [ ] change needed |
| P14 run in behind | faithful | agree | [ ] agree [ ] change needed |
| P15 run ahead of the ball | faithful; the header contradicts itself | **header fix needed** | [ ] agree [ ] change needed |
| P16 press from a goal kick | faithful in the query; one header line misdescribes it, and one narrowing isn't listed | **header fix needed** | [ ] agree [ ] change needed |

## P09 2-2 box rest defence
> "The 2-2 shape consists of four players forming the restdefence in a 2-2 stagger." (Spielverlagerung)

- The query takes our four deepest outfield players behind the ball, in two lines of two (x within 4 m), with the lines 5-15 m apart. It is checked at each of our controlling events.
- The listed choices (deepest four, x-only stagger, placeholder numbers, one match per event rather than per shape) narrow or approximate. None changes the idea, which is four players in a 2-2.
- Not a fidelity problem, but worth knowing: on StatsBomb 360 it is almost never definite (3 true out of 1,436 for Italy), as the header predicts. On tracking it would be definite.

## P10 build-up attack
> "The number of open-play sequences that contain 10+ passes and either end in a shot or have at least one touch in the opposition's box." (Opta)

- Sequence = our possession (1.8), open play at its first event, 10+ passes, then a shot or a touch in their box in the same possession.
- Listed widenings: a 1.8 possession is not ended by a dead ball, so it can run longer than an Opta sequence. "End in a shot" becomes "a shot after the 10th pass" (3.2 has no "last event"). Both are listed, and the idea (long open-play build-up reaching the box or a shot) is kept.

## P11 pressed sequence
> "The number of open-play sequences starting in their defensive third where the opposition has three or fewer passes, and the sequence ends in their own half." (Opta)

- The query reads "their" as **the pressed team's** defensive third (the opponent's possession, kept pinned back). The header says this differs from the corpus paraphrase and asks the team to confirm.
- **Decide first.** Under the other reading, the condition is about the pressing team's own third, which changes what the pattern is about. Either confirm the pressed-team reading (and fix the corpus paraphrase to match), or rewrite the query.
- Claude's reading: in Opta's metric "their" refers to the team being pressed, so the query's reading looks right. The paraphrase is what should change.

## P12 cross
> "A ball played from a wide position that targets a teammate(s) in a central area in close proximity to the goal. The delivery must have an element of lateral movement…" (Opta)

- Wide start in their half, end in the central zone at box depth, at least 5 m of lateral movement. Corners are excluded. "Targets a teammate" is read from the end location.
- All listed. The narrowings (their half only, no corners) are reasonable, and the header says Opta gives no numbers.
- One question for the comparison of definitions (Zesan's Dec 15-16 task): Opta counts crosses from corners separately in some products. Check the excluded-corners choice against the source page before citing it.

## P13 set-piece attempt
> "…the ball starts from a dead-ball situation such as a corner, a free-kick, a penalty or a throw-in and results in a shot before the phase of play has broken down into open play." (Opta)

- Two steps: our restart event `r`, then our shot `s` within 10 s, with no opponent possession of 3 s or more in between.
- **Problem:** a shot that *is* the restart (a direct free kick, a penalty) can't be both `r` and `s`, so it is not matched. The header lists only the penalty. Direct free-kick shots are a large part of set-piece attempts, so this narrows the pattern noticeably.
- **Suggested fix:** list direct free kicks in the header. Better, add a second pattern in the same file, `PATTERN set_piece_attempt_direct ON match M: s : shot(team = US, restart IN {free_kick, penalty, corner}) RETURN instant(s.t);`. Its matches together with the existing ones cover the sentence. The frozen grammar allows it.

## P14 run in behind
> "Run in Behind: a run into space behind the opponent's last defensive line" (SkillCorner)

- An off-ball run (5.5 m/s or faster, mostly forward, not the carrier, at least 1 s) inside our possession. It starts on or before their last line and is beyond it at some frame.
- Faithful. "Into space" is not tested separately, but being behind the last line is the space the sentence means. The numbers are listed as placeholders.
- It now runs on both tracking sources (Metrica 4 / 5, IDSSE 1 / 3), which gives you clips to look at.

## P15 run ahead of the ball
> "Run Ahead of the Ball: a run originating ahead of the player in possession, running towards the opponent's goal but not going beyond the last defensive line" (SkillCorner)

- Same run as P14, never beyond the last line, starting ahead of the ball.
- Faithful. "Ahead of the ball" stands in for "ahead of the player in possession", and this is listed.
- **Header fix:** the Choices list still says "the last carrier earlier in the same possession is used", while "Changes from the draft" says it is now the ball. Delete the old bullet so the header says one thing.

## P16 press from a goal kick
> "Rather than sitting off and waiting for play to develop, the highest-pressing sides position players aggressively to block central progression and force the opposition into a mistake, a wide pressing trap, or to play long." (Coaches' Voice, "Pressing from restarts")

- At their goal kick, at least 3 of our outfield players are in the central lane of our attacking third. Then a mistake (failed kick and a regain within 3 s), a trap (a wide kick and a regain in the wide zone within 8 s), or a long kick (40 m or more).
- The query is faithful to the sentence.
- **Header fix 1:** the header says the long branch "does not look at the press, so any long goal kick matches it". That's not what the query does: the 3-player setup is outside the `OR`, so it applies to the long branch too. The header should say "the long branch checks the setup but not what follows".
- **Header fix 2:** the section is "pressing from restarts", but the query only takes goal kicks. That's a reasonable narrowing, but it isn't listed.

## After ticking

When all eight are ticked, add a line to each query header, `-- Checked (D-064): Zesan, <date>`, and update reviewer feedback item 3 in `docs/feedback.md`.
