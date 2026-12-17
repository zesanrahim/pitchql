"""Score label-backed corpus queries against StatsBomb's own labels (docs/scoring.md).

  python3 scripts/score_labels.py [--data data/statsbomb] [--matches ID,ID,...]   (default: every match in the data folder)
                                  [--out disagreements.json] [-j N]

Each query runs on every match with both teams as US. The query's answer is compared
with the provider's flag, which the queries never read (it lives in Event.extra).
Unit of comparison:
  event patterns       the event the query returns (P02, P07, P19, P20)
  possession patterns  the StatsBomb possession the match starts in (P03, P06, P32);
                       for P03 that is the possession of our first move after the turnover
A unit the query returns as `unknown` counts as found in the "possible" columns
and as not found in the "definite" columns.
"""
import argparse
import json
import sys
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pitchql.__main__ import load  # noqa: E402
from pitchql.evaluate import run_pattern  # noqa: E402
from pitchql.load_statsbomb import load_match  # noqa: E402


# pattern: (provider label, unit, step that holds the unit, label test on an Event)
SCORED = {
    "P02": ("counterpress", "event", "a", lambda e: bool(e.extra.get("counterpress"))),
    "P07": ("pass.switch", "event", "p", lambda e: bool(e.extra.get("pass.switch"))),
    "P19": ("pass.technique = Through Ball", "event", "p",
            lambda e: e.extra.get("pass.technique") == "Through Ball"),
    "P20": ("pass.shot_assist", "event", "p", lambda e: bool(e.extra.get("pass.shot_assist"))),
    "P03": ("play_pattern = From Counter", "poss", "t", lambda e: e.extra.get("sb_play_pattern") == "From Counter"),
    "P06": ("play_pattern = From Corner", "poss", "c", lambda e: e.extra.get("sb_play_pattern") == "From Corner"),
    "P32": ("play_pattern = From Free Kick", "poss", "f", lambda e: e.extra.get("sb_play_pattern") == "From Free Kick"),
}


def unit_key(kind, e):
    return e.extra["sb_possession"] if kind == "poss" else e.seq


def unit_event(pid, step, bindings):
    """The event whose possession (or seq) names the unit. P03 starts at our turnover event, but when that
    event is an interception StatsBomb files it in the other team's possession; the counter-attack is the
    possession of our first move after it."""
    if pid == "P03" and bindings.get("m"):
        return bindings["m"][0]
    return bindings.get(step)


def work(job):
    data, mid, side = job
    out = {}
    for pid, (label, kind, step, test) in SCORED.items():
        prog = load(str(ROOT / "queries" / f"{pid}.pql"), [str(ROOT / "queries" / "lib" / "events.pql")])
        m = load_match(data, mid, us=side)
        us_events = [e for e in m.events if e.team == "US"]
        if kind == "poss":
            us_id = m.us.id
            labelled = {e.extra["sb_possession"] for e in m.events
                        if e.extra.get("sb_possession_team") == us_id and test(e)}
        else:
            labelled = {e.seq for e in us_events if test(e)}
        truth = {}
        for r in run_pattern(m, prog, prog.patterns[0]):
            ev = unit_event(pid, step, r.bindings)
            if ev is None:
                continue
            k = unit_key(kind, ev)
            truth[k] = "true" if (r.truth is True or truth.get(k) == "true") else "unknown"
        info = {e.seq: e for e in m.events}
        by_key = {}
        for e in m.events:
            by_key.setdefault(unit_key(kind, e), e)
        out[pid] = {
            "labelled": sorted(labelled),
            "true": sorted(k for k, v in truth.items() if v == "true"),
            "unknown": sorted(k for k, v in truth.items() if v == "unknown"),
            "types": {str(k): by_key[k].extra.get("sb_type") for k in set(labelled) | set(truth) if k in by_key},
        }
    return {"match": mid, "us": side, "res": out}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default=str(ROOT / "data" / "statsbomb"))
    ap.add_argument("--matches", help="comma-separated match ids (default: every match in matches_*.json with files in --data)")
    ap.add_argument("--out", help="write every unit (found / missed / extra) as JSON")
    ap.add_argument("-j", type=int, default=4)
    a = ap.parse_args()
    if a.matches:
        mids = [int(x) for x in a.matches.split(",")]
    else:   # every match listed in a matches_*.json file whose events and 360 file are present
        listed = [m["match_id"] for f in sorted(Path(a.data).glob("matches_*.json")) for m in json.loads(f.read_text())]
        mids = [i for i in listed if (Path(a.data) / f"events_{i}.json").exists() and (Path(a.data) / f"360_{i}.json").exists()]
    jobs = [(a.data, mid, side) for mid in mids for side in ("home", "away")]
    with Pool(a.j) as p:
        runs = p.map(work, jobs, chunksize=1)

    tot = defaultdict(Counter)
    for run in runs:
        for pid, r in run["res"].items():
            lab, t, u = set(r["labelled"]), set(r["true"]), set(r["unknown"])
            c = tot[pid]
            c["labelled"] += len(lab)
            c["found_true"] += len(t)
            c["found_unknown"] += len(u)
            c["tp_def"] += len(t & lab)
            c["tp_pos"] += len((t | u) & lab)
            c["unknown_labelled"] += len(u & lab)
            c["unknown_unlabelled"] += len(u - lab)
            c["fp_def"] += len(t - lab)
            c["fp_pos"] += len((t | u) - lab)
            c["fn_def"] += len(lab - t)
            c["fn_pos"] += len(lab - (t | u))

    def ratio(a_, b_):
        return f"{a_ / b_:.2f}" if b_ else "n/a"

    print(f"Matches: {len(mids)} ({', '.join(map(str, mids))}), both teams as US.\n")
    print("| query | label | labelled | found (true + unknown) | precision definite | recall definite | precision possible | recall possible |")
    print("|---|---|---|---|---|---|---|---|")
    for pid, (label, *_rest) in SCORED.items():
        c = tot[pid]
        print(f"| {pid} | {label} | {c['labelled']} | {c['found_true']} + {c['found_unknown']} | "
              f"{ratio(c['tp_def'], c['found_true'])} | {ratio(c['tp_def'], c['labelled'])} | "
              f"{ratio(c['tp_pos'], c['found_true'] + c['found_unknown'])} | {ratio(c['tp_pos'], c['labelled'])} |")
    print("\n| query | TP (definite) | FP (definite) | FN (definite) | unknown & labelled | unknown & unlabelled | FN (even possible) |")
    print("|---|---|---|---|---|---|---|")
    for pid in SCORED:
        c = tot[pid]
        print(f"| {pid} | {c['tp_def']} | {c['fp_def']} | {c['fn_def']} | {c['unknown_labelled']} | "
              f"{c['unknown_unlabelled']} | {c['fn_pos']} |")
    if a.out:
        Path(a.out).write_text(json.dumps(runs))


if __name__ == "__main__":
    main()
