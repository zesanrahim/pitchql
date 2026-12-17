"""Trace every disagreement between a corpus query and its StatsBomb label (docs/scoring.md).

  python3 scripts/score_labels.py --out /path/dis.json          # first, on all matches
  python3 scripts/trace_disagreements.py /path/dis.json [--data data/statsbomb] [--out trace.json] [-j N]

Traces: P03 misses, P20 extras and misses, P19 misses, P07 misses. Each unit gets one cause.
The queries never read labels; the labels are read here, after the query ran. Query variants
(one test relaxed at a time) are built from the query text in a temp folder; the files in queries/
are not touched.
"""
import argparse
import json
import math
import sys
import tempfile
from collections import Counter, defaultdict
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from pitchql.__main__ import load  # noqa: E402
from pitchql.evaluate import run_pattern  # noqa: E402
from pitchql.load_statsbomb import load_match  # noqa: E402

LIB = [str(ROOT / "queries" / "lib" / "events.pql")]
LIB19 = [str(ROOT / "queries" / "lib" / "runs.pql")]
TRIVIAL = "sum(end_location.x - location.x OF m) >= -1000m"

P03_VARIANTS = {   # one test relaxed (replaced by something always true)
    "no_third": ("NOT t.location IN AttThird@US", TRIVIAL),
    "no_directness": ("/ sum(distance(location, end_location) OF m) >= 0.75", "/ sum(distance(location, end_location) OF m) >= -100"),
    "no_gain": (">= 15.75m", ">= -1000m"),
}
P19_VARIANTS = {
    "start_only": ("AND p.end_location.x > last_line(OPP, p.t)", "AND p.end_location.x > -1000m"),
    "end_only": ("WHERE p.location.x     < last_line(OPP, p.t)", "WHERE p.location.x > -1000m"),
}


def variant(tmp, pid, name, old, new):
    text = (ROOT / "queries" / f"{pid}.pql").read_text(encoding="utf-8")
    assert text.count(old) == 1, (pid, name, old)
    f = Path(tmp) / f"{pid}_{name}.pql"
    f.write_text(text.replace(old, new), encoding="utf-8")
    return f


def found_units(m, prog, kind):
    """seq (event units) or StatsBomb possession id (P03: possession of our first move)."""
    out = set()
    for r in run_pattern(m, prog, prog.patterns[0]):
        if kind == "p03":
            ev = (r.bindings.get("m") or [None])[0]
            if ev is not None:
                out.add(ev.extra["sb_possession"])
        else:
            ev = r.bindings.get("p")
            if ev is not None:
                out.add(ev.seq)
    return out


def trace_match(job):
    data, mid, side, want = job
    m = load_match(data, mid, us=side)
    by_seq = {e.seq: e for e in m.events}
    res = defaultdict(list)
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "lib").symlink_to(ROOT / "queries" / "lib")   # INCLUDE lib/... is relative to the query
        # ---- P03 misses: one cause per missed possession
        if want.get("P03"):
            full = found_units(m, load(str(ROOT / "queries" / "P03.pql"), LIB), "p03")
            vf = {n: found_units(m, load(str(variant(tmp, "P03", n, o, w)), LIB), "p03") for n, (o, w) in P03_VARIANTS.items()}
            # a turnover followed by any moves, no other test
            t_only = tmp + "/P03_t_only.pql"
            txt = (ROOT / "queries" / "P03.pql").read_text(encoding="utf-8")
            txt = txt.replace("NOT t.location IN AttThird@US", TRIVIAL).replace("/ sum(distance(location, end_location) OF m) >= 0.75", "/ sum(distance(location, end_location) OF m) >= -100").replace(">= 15.75m", ">= -1000m")
            Path(t_only).write_text(txt, encoding="utf-8")
            vf["t_only"] = found_units(m, load(t_only, LIB), "p03")
            t_prog = load(t_only, LIB)
            bound = {}   # possession -> the longest m our query binds for it
            for r in run_pattern(m, t_prog, t_prog.patterns[0]):
                ms = r.bindings.get("m") or []
                if ms and len(ms) > len(bound.get(ms[0].extra["sb_possession"], [])):
                    bound[ms[0].extra["sb_possession"]] = ms
            for pos in want["P03"]:
                if pos in full:
                    continue
                evs = [e for e in m.events if e.team == "US" and e.extra.get("sb_possession") == pos
                       and e.type in ("pass", "carry", "shot") and e.location is not None and getattr(e, "end_location", None) is not None]
                gain = sum(e.end_location[0] - e.location[0] for e in evs)
                trav = sum(math.dist(e.location, e.end_location) for e in evs)
                direct = gain / trav if trav else None
                if pos not in vf["t_only"]:
                    cause = "no_turnover_by_our_rule"
                elif direct is not None and direct >= 0.75 and gain >= 15.75:
                    cause = "ok_inside_sb_possession_but_missed"   # possession length or turnover event
                elif direct is None or direct < 0.75:
                    cause = "directness_low_in_sb_possession"
                else:
                    cause = "gain_short_in_sb_possession"
                mq = bound.get(pos, [])
                outside = sum(1 for e in mq if e.extra.get("sb_possession") != pos)
                res["P03"].append({"match": mid, "us": side, "possession": pos, "cause": cause,
                                   "m_len": len(mq), "m_outside_sb_possession": outside,
                                   "direct_sb": None if direct is None else round(direct, 2), "gain_sb": round(gain, 1),
                                   "recovered_by": [n for n in vf if pos in vf[n]]})
        # ---- P20 extras and misses
        if want.get("P20"):
            raw = json.loads((Path(data) / f"events_{mid}.json").read_text(encoding="utf-8"))
            ev_by_index = {e["index"]: e for e in raw}
            shot_by_key = {e["shot"]["key_pass_id"]: e for e in raw if e["type"]["name"] == "Shot" and e["shot"].get("key_pass_id")}
            p20 = load(str(ROOT / "queries" / "P20.pql"), LIB)
            matched = {}   # pass seq -> shot seq the query paired it with (the earliest)
            for r in run_pattern(m, p20, p20.patterns[0]):
                a_, b_ = r.bindings.get("p"), r.bindings.get("s")
                if a_ is not None and b_ is not None and (a_.seq not in matched or b_.seq < matched[a_.seq]):
                    matched[a_.seq] = b_.seq
            for kind in ("extra", "miss"):
                for seq in want["P20"][kind]:
                    p = ev_by_index.get(seq)
                    if p is None:
                        continue
                    nxt = ev_by_index.get(matched[seq]) if seq in matched else None
                    delay = None if nxt is None else round((nxt["minute"] * 60 + nxt["second"]) - (p["minute"] * 60 + p["second"]), 0)
                    if kind == "miss":
                        cause = "labelled_assist_is_failed_pass" if p["pass"].get("outcome") else "other"
                    elif nxt is None:
                        cause = "query_found_no_shot"
                    elif nxt["shot"].get("key_pass_id") and nxt["shot"]["key_pass_id"] != p["id"]:
                        cause = "shot_is_assisted_by_another_pass"
                    elif not nxt["shot"].get("key_pass_id"):
                        cause = "shot_has_no_key_pass"
                    else:
                        cause = "same_pass_linked"
                    res["P20_" + kind].append({"match": mid, "us": side, "seq": seq, "cause": cause, "delay_s": delay,
                                               "same_possession": nxt is not None and nxt["possession"] == p["possession"]})
        # ---- P19 misses
        if want.get("P19"):
            vf = {n: found_units(m, load(str(variant(tmp, "P19", n, o, w)), LIB19), "ev") for n, (o, w) in P19_VARIANTS.items()}
            for seq in want["P19"]:
                e = by_seq.get(seq)
                if e is None:
                    continue
                s, en = e.location, e.end_location
                res["P19"].append({"match": mid, "us": side, "seq": seq, "outcome": e.outcome,
                                   "length": round(math.dist(s, en), 1), "gain_x": round(en[0] - s[0], 1),
                                   "starts_behind_line": seq in vf["start_only"],
                                   "ends_beyond_line": seq in vf["end_only"]})
        # ---- P07 misses: width crossed
        if want.get("P07"):
            for seq in want["P07"]:
                e = by_seq.get(seq)
                if e is not None:
                    res["P07"].append({"match": mid, "us": side, "seq": seq, "width": round(abs(e.end_location[1] - e.location[1]), 3)})
    return dict(res)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("dis")
    ap.add_argument("--data", default=str(ROOT / "data" / "statsbomb"))
    ap.add_argument("--out")
    ap.add_argument("-j", type=int, default=4)
    a = ap.parse_args()
    runs = json.loads(Path(a.dis).read_text())
    jobs = []
    for r in runs:
        R = r["res"]
        want = {}
        found = lambda pid: set(R[pid]["true"]) | set(R[pid]["unknown"])
        lab = lambda pid: set(R[pid]["labelled"])
        w = {"P03": sorted(lab("P03") - found("P03")),
             "P20": {"extra": sorted(set(R["P20"]["true"]) - lab("P20")), "miss": sorted(lab("P20") - found("P20"))},
             "P19": sorted(lab("P19") - found("P19")),
             "P07": sorted(lab("P07") - found("P07"))}
        if w["P03"] or w["P20"]["extra"] or w["P20"]["miss"] or w["P19"] or w["P07"]:
            jobs.append((a.data, r["match"], r["us"], w))
    with Pool(a.j) as p:
        outs = p.map(trace_match, jobs, chunksize=1)
    allr = defaultdict(list)
    for o in outs:
        for k, v in o.items():
            allr[k] += v
    for k in ("P03", "P20_extra", "P20_miss"):
        print(k, len(allr[k]), dict(Counter(x["cause"] for x in allr[k])))
    p03 = allr["P03"]
    print("P03 m runs past the StatsBomb possession:", sum(x["m_outside_sb_possession"] > 0 for x in p03), "of", len(p03),
          "| of the", sum(x["cause"] == "ok_inside_sb_possession_but_missed" for x in p03), "that pass inside it:",
          sum(x["m_outside_sb_possession"] > 0 for x in p03 if x["cause"] == "ok_inside_sb_possession_but_missed"))
    p19 = allr["P19"]
    print("P19", len(p19), "outcome", dict(Counter(x["outcome"] for x in p19)),
          "| starts behind their last line:", sum(x["starts_behind_line"] for x in p19), "| ends beyond it:", sum(x["ends_beyond_line"] for x in p19),
          "| length<=23:", sum(x["length"] <= 23 for x in p19))
    w = [x["width"] for x in allr["P07"]]
    print("P07", len(w), "widths", sorted(Counter(w).items()))
    if a.out:
        Path(a.out).write_text(json.dumps(allr))


if __name__ == "__main__":
    main()
