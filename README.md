# PitchQL

A declarative query language for tactical patterns in soccer data, with a formal semantics and a naive reference interpreter. Course project (Carleton University) by Zesan Rahim, Kieran Aston and Bashir Kadri, sub-project P3-a1 of the CARDS research programme.

A query says what a pattern looks like, for example "the opponent builds up on the left, our press forces a back-pass, and within eight seconds we regain the ball in their half with at least three players ahead of it" (`queries/P01.pql`). The interpreter finds every match in a match file and says for each one whether it is **true**, **false** or **unknown**. Unknown happens because StatsBomb 360 frames only show players inside a `visible_area`, so a count can depend on players we cannot see.

## What is where

| path | what |
|---|---|
| `docs/semantics.md` | the formal semantics: data model, type system, grammar, meaning, and the log of decisions (D-001 to D-069). Frozen. |
| `docs/interpreter.md` | what the interpreter runs, and every choice it made |
| `docs/loader_statsbomb.md` | how StatsBomb data is loaded |
| `docs/data_preview.md` | where the example data comes from and what it contains |
| `docs/schedule.md`, `docs/feedback.md` | project schedule; reviewer questions and our answers |
| `corpus/corpus_2.yaml` | the 32 patterns (P01-P32), v0.3.0. `corpus/corpus.json` is the older 44-pattern record and is kept unchanged. |
| `queries/` | one `.pql` query per pattern, plus shared libraries in `queries/lib/` (`events`, `zones`, `units`, `runs`) |
| `pitchql/` | the code (see below) |
| `tests/` | unit tests |
| `baselines/` | the same patterns in pandas, SQL `MATCH_RECOGNIZE` and FlinkCEP, with size and coverage comparisons |
| `scripts/make_data_preview.py` | regenerates `docs/data_preview.md` |

## How to run

Python 3.9 or newer, standard library only. No install step.

```
# 1. Get the sample data (git-ignored; see docs/loader_statsbomb.md)
mkdir -p data/statsbomb
B=https://raw.githubusercontent.com/statsbomb/open-data/master/data
curl -sSfL -o data/statsbomb/events_3795506.json $B/events/3795506.json
curl -sSfL -o data/statsbomb/360_3795506.json    $B/three-sixty/3795506.json
curl -sSfL -o data/statsbomb/matches_55_43.json  $B/matches/55/43.json

# 2. Check that queries parse and type-check
python3 -m pitchql check queries/*.pql

# 3. Run a query on a match
python3 -m pitchql run queries/P20.pql
python3 -m pitchql run queries/P01.pql --include queries/lib/events.pql --match 3795506 --us both

# 4. Tests (some are skipped if the sample data is missing)
python3 -m unittest discover tests
```

`run` options: `--data DIR`, `--match ID`, `--us home|away|both` (which team is `US`), `--include LIB`, `--limit N`. Output is one line per team (matches, how many true, how many unknown), then the matches with their time range and bound events.

## How the code works

A query goes through four stages.

1. **Parse** (`pitchql/syntax.py`). A tokenizer and parser turn the query text into an abstract syntax tree (semantics section 3). A pattern is a list of *steps* (`b : pass(...){2,}`), each naming events, with order words (`AFTER`, `BEFORE`), a `WHERE` condition, and a `RETURN` clause.
2. **Check types** (`pitchql/types.py`). Rejects nonsense before anything runs: mixing units (`location <= 8s`), wrong argument types, repeated steps used as single events (section 2).
3. **Load data** (`pitchql/load_statsbomb.py`, `pitchql/model.py`). Reads StatsBomb events and 360 frames into one shared data model. Events are put in a total order by (`period`, `t`, `seq`), so tied timestamps still have an order. The `teammate` flag in 360 frames is turned into `US` / `OPP`. Period 5 (shoot-out) is dropped.
4. **Evaluate** (`pitchql/evaluate.py`). Computes possessions, then matches steps against events. Conditions use three-valued logic. To count players "ahead of the ball" when some are off camera, it tries positions for the unseen players on a 1 m grid and returns a range: *at least k* is true if even the listed players reach k, false if even adding every possible unseen player falls short, and unknown in between. The result is then cut down to one match per ending event and one per start event (D-033, D-069).

The interpreter is naive on purpose. It follows the semantics document and does not try to be fast, so that it does not define the language by accident.

## What runs and what does not

- **Runs:** StatsBomb events and 360 frames. All 32 queries parse and type-check. Event-based queries run (for example P01, P02, P04, P07, P17, P19, P20, P23, P24 on the sample).
- **Does not run yet:** anything that needs 25 Hz tracking (`STATE`, `speed`, `velocity`, `player` and `possession` steps). The interpreter stops with a "needs tracking" message. Tracking patterns (P14, P22, P25 and others) are parsed and checked by hand. The IDSSE and Metrica loaders are not written yet.
- **Press-trap (P01):** the matcher is tested on hand-built matches (true, unknown, false, window, too few players). It finds no match in the real matches tried so far, and a separate hand check agrees: the strict reading of "build-up on the left" is rare. See `docs/interpreter.md`.
- **Out of scope:** compiler and optimiser (P3-a2), live streaming backend, LLM authoring (P3-b), TactiBench (P3-c), and the 2-D animation viewer (backlog).

## Evaluation

Event-based patterns are checked against StatsBomb's own labels, and every disagreement is explained (for example P20 shot assist, in `docs/interpreter.md`). Tracking patterns are checked by hand on sampled matches. Baseline sizes and coverage are in `baselines/SIZES.md` and `baselines/COVERAGE.md`. Only the pandas baselines have been run; the SQL and FlinkCEP files are written by hand and unrun.

## Data and attribution

- **StatsBomb open data.** Attribution required, non-commercial use only. https://github.com/statsbomb/open-data
- **IDSSE (DFL).** Bassek et al. 2025, "An integrated dataset of spatiotemporal and event data in elite soccer", CC BY 4.0. https://doi.org/10.6084/m9.figshare.28196177 and https://github.com/spoho-datascience/idsse-data
- **Metrica Sports sample data.** No licence file; the project asks users to be responsible and to acknowledge the source for anything public. https://github.com/metrica-sports/sample-data

`data/` is git-ignored, so none of this data is in the repo. Coordinates differ by source (StatsBomb 120x80, Metrica normalised, IDSSE 105x68 centred), and StatsBomb flips attacking direction between periods, so "left" is always defined from the attacking team's direction.
