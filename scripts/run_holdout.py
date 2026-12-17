"""Run the holdout queries P33-P40 once (docs/holdout_protocol.md).

  python3 scripts/run_holdout.py --source statsbomb [-j 4] [--out holdout_statsbomb.json]
  python3 scripts/run_holdout.py --source metrica --matches 1,2,3
  python3 scripts/run_holdout.py --source idsse --matches J03WMX

Each query runs once on every match, with both teams as US. Nothing is retried or changed
between runs. Per query and source it prints: runs, runs that errored (with the message),
matches found (true / unknown), and the time. The queries never read provider labels.
"""
import argparse
import json
import sys
import time
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pitchql.__main__ import DEFAULTS, load, loader   # noqa: E402
from pitchql.evaluate import EvalErr, NeedsTracking, run_pattern   # noqa: E402

PIDS = [f"P{n}" for n in range(33, 41)]


def work(job):
    source, data, mid, side, pid = job
    t0 = time.time()
    out = {"source": source, "match": mid, "us": side, "pid": pid, "patterns": {}}
    try:
        prog = load(str(ROOT / "queries" / f"{pid}.pql"), [])
        m = loader(source)(data, mid, side)
        for pat in prog.patterns:
            try:
                res = run_pattern(m, prog, pat)
                out["patterns"][pat.name] = {"true": sum(r.truth is True for r in res),
                                             "unknown": sum(r.truth is not True for r in res)}
            except NeedsTracking as e:
                out["patterns"][pat.name] = {"not_run": f"needs tracking: {e}"}
            except Exception as e:   # recorded, never retried
                out["patterns"][pat.name] = {"error": f"{type(e).__name__}: {e}"[:300]}
    except Exception as e:
        out["error"] = f"{type(e).__name__}: {e}"[:300]
    out["secs"] = round(time.time() - t0, 1)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", default="statsbomb", choices=sorted(DEFAULTS))
    ap.add_argument("--data")
    ap.add_argument("--matches")
    ap.add_argument("--out")
    ap.add_argument("-j", type=int, default=4)
    a = ap.parse_args()
    data = a.data or str(ROOT / DEFAULTS[a.source][0])
    if a.matches:
        mids = a.matches.split(",")
    elif a.source == "statsbomb":
        listed = [m["match_id"] for f in sorted(Path(data).glob("matches_*.json")) for m in json.loads(f.read_text())]
        mids = [str(i) for i in listed if (Path(data) / f"events_{i}.json").exists() and (Path(data) / f"360_{i}.json").exists()]
    else:
        mids = [DEFAULTS[a.source][1]]
    jobs = [(a.source, data, mid, side, pid) for pid in PIDS for mid in mids for side in ("home", "away")]
    # every finished job is appended to <out>.jsonl at once; rerunning skips those jobs
    log = Path(a.out + ".jsonl") if a.out else None
    runs = [json.loads(x) for x in log.read_text().splitlines()] if log and log.exists() else []
    done = {(r["pid"], r["match"], r["us"]) for r in runs}
    jobs = [j for j in jobs if (j[4], j[2], j[3]) not in done]
    jobs.sort(key=lambda j: j[4] == "P39")   # the slowest query last
    with Pool(a.j) as p:
        for r in p.imap_unordered(work, jobs, chunksize=1):
            runs.append(r)
            if log:
                with log.open("a") as f:
                    f.write(json.dumps(r) + "\n")
            print(f"{len(runs)} {r['pid']} {r['match']} {r['us']} {r['secs']}s", file=sys.stderr, flush=True)
    if a.out:
        Path(a.out).write_text(json.dumps(runs))

    agg = defaultdict(Counter)
    errs = defaultdict(Counter)
    secs = Counter()
    for r in runs:
        secs[r["pid"]] += r["secs"]
        if "error" in r:
            agg[(r["pid"], "-")]["errors"] += 1
            errs[(r["pid"], "-")][r["error"]] += 1
            continue
        for name, v in r["patterns"].items():
            c = agg[(r["pid"], name)]
            c["runs"] += 1
            if "error" in v:
                c["errors"] += 1
                errs[(r["pid"], name)][v["error"]] += 1
            elif "not_run" in v:
                c["not_run"] += 1
                errs[(r["pid"], name)][v["not_run"]] += 1
            else:
                c["true"] += v["true"]
                c["unknown"] += v["unknown"]
                c["runs_with_match"] += (v["true"] + v["unknown"]) > 0
    print(f"Source: {a.source}. Matches: {len(mids)}, both teams as US ({2 * len(mids)} runs per pattern).\n")
    print("| query | pattern | runs | errors / not run | true | unknown | runs with a match | seconds |")
    print("|---|---|---|---|---|---|---|---|")
    for (pid, name), c in sorted(agg.items()):
        print(f"| {pid} | {name} | {c['runs']} | {c['errors']} / {c['not_run']} | {c['true']} | {c['unknown']} | "
              f"{c['runs_with_match']} | {secs[pid]:.0f} |")
    for key, cnt in sorted(errs.items()):
        for msg, n in cnt.most_common(3):
            print(f"\n{key[0]} {key[1]}: {n} x {msg}")


if __name__ == "__main__":
    main()
