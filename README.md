# PitchQL

A declarative query language for tactical patterns in soccer data, with a formal semantics and a naive reference interpreter. Course project (COMP 5118, Carleton University). It is sub-project P3-a1 of the CARDS research program ("From Pixels to Decisions").

Team: Zesan Rahim, Kieran Aston, Bashir Kadri, Kevin Ngeleka.

A pattern such as the press-trap, *"opponent builds up on the left, our press forces a back-pass, and within eight seconds we regain possession in their half with at least three players ahead of the ball"*, is written as (`queries/P01.pql`):

```
PATTERN left_press_trap ON match M:
  b  : pass(team = OPP, location IN LeftBuildupThird@OPP){2,};
  p  : pressure(team = US)+ AFTER b.first BEFORE bp;
  bp : pass(team = OPP, angle_from_straight_back <= 45deg);
  r  : regain(team = US)
  WHERE r.location IN OppHalf@US
    AND same_possession(b.first, bp)
    AND gameclock(r) - gameclock(bp) <= 8s
    AND count(players(US, r.t) WHERE x > ball.x) >= 3
  RETURN clip(b.first.t - 2s, r.t + 5s);
```

Every match comes back **true**, **unknown** (possible, for example when a player is off camera in a StatsBomb 360 frame) or is discarded as false.

## Quick start

Python 3.9 or newer, standard library only. `pandas` is needed only for the baselines.

```
python3 -m unittest discover tests                 # tests; data-dependent ones skip without data
python3 -m pitchql check queries/*.pql             # parse and type-check all 32 corpus queries
python3 -m pitchql run queries/P20.pql             # StatsBomb sample match, both teams as US
python3 -m pitchql run queries/P22.pql --source metrica
python3 -m pitchql run queries/P14.pql --source idsse
```

The `run` examples need the data downloaded first (see Data below).

`run` options: `--source statsbomb|metrica|idsse`, `--match ID`, `--us home|away|both`, `--include LIB`, `--limit N`.

## Data

Nothing is stored in the repo (`data/` is git-ignored). Download commands:

| source | what | commands |
|---|---|---|
| StatsBomb open data | events and 360 frames, one sample match (Euro 2020 final) | `docs/loader_statsbomb.md` |
| Metrica sample data | Sample Game 1: events and 25 Hz tracking (anonymised) | `docs/loader_tracking.md` |
| IDSSE (DFL) | Köln v Bayern 2022/23: events and 25 Hz tracking (418 MB) | `docs/loader_tracking.md` |

## Where things are

| path | what |
|---|---|
| `docs/semantics.md` | the specification: data model (1), type system (2), syntax (3), meaning (4), decision log |
| `corpus/corpus_2.yaml` | the 32 requirement patterns, with sources and verbatim sentences |
| `queries/P01.pql` … `P32.pql`, `queries/lib/` | every corpus pattern in PitchQL, with a header listing each choice made |
| `pitchql/` | parser and type checker (`syntax.py`, `types.py`), evaluator (`evaluate.py`), loaders |
| `docs/interpreter.md` | how the interpreter works, the choices it made, the status of every query |
| `docs/press_trap_offline.md`, `docs/press_trap_streaming.md` | the press-trap worked by hand, offline and streaming |
| `docs/scoring.md`, `docs/holdout_results.md`, `docs/handcheck_tracking.md` | evaluation: label scores, the holdout set, the hand check of tracking results |
| `docs/definitions.md` | three published definitions of a cross, compared on the same data |
| `baselines/` | the same patterns in pandas, SQL `MATCH_RECOGNIZE` and FlinkCEP, with size counts |
| `scripts/` | corpus check, query runner, size counts, definition comparison |

## Data attribution

- **StatsBomb open data** (https://github.com/statsbomb/open-data). Used under StatsBomb's open-data terms: attribution required, non-commercial use.
- **IDSSE**: Bassek, M., et al. (2025). *An integrated dataset of spatiotemporal and event data in elite soccer.* Data: https://doi.org/10.6084/m9.figshare.28196177, code: https://github.com/spoho-datascience/idsse-data. License CC BY 4.0.
- **Metrica Sports sample data** (https://github.com/metrica-sports/sample-data). The repository asks users to acknowledge the source.
