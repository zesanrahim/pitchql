"""Command line.

  python3 -m pitchql check queries/*.pql
  python3 -m pitchql run queries/P20.pql --data data/statsbomb --match 3795506 [--us both] [--include queries/lib/events.pql]
"""
from __future__ import annotations

import argparse
import sys
import time

from .model import UNKNOWN
from .syntax import Program, SyntaxErr, parse_file
from .types import check, uses_tracking


def load(path, includes) -> Program:
    prog = parse_file(path)
    for inc in includes or []:
        lib = parse_file(inc)
        have = {d.name for d in prog.defines}
        prog.defines = [d for d in lib.defines if d.name not in have] + prog.defines
        have = {z.name for z in prog.zones}
        prog.zones = [z for z in lib.zones if z.name not in have] + prog.zones
    return prog


def fmt_t(period, t):
    return f"P{period} {int(t // 60):02d}:{t % 60:04.1f}"


def cmd_check(args) -> int:
    bad = 0
    for f in args.files:
        try:
            prog = load(f, args.include)
        except SyntaxErr as e:
            print(f"{f}: SYNTAX  {e}")
            bad += 1
            continue
        errs = check(prog)
        if errs:
            bad += 1
            print(f"{f}: TYPE")
            for e in errs:
                print(f"    {e}")
            continue
        needs = sorted({n for p in prog.patterns for n in uses_tracking(prog, p)})
        print(f"{f}: OK" + (f"  (needs tracking: {', '.join(needs)})" if needs else ""))
    return 1 if bad else 0


def cmd_run(args) -> int:
    from .evaluate import EvalErr, NeedsTracking, run_pattern
    from .load_statsbomb import load_match
    prog = load(args.file, args.include)
    errs = check(prog)
    if errs:
        print("rejected by the type checker:")
        for e in errs:
            print("   ", e)
        return 1
    sides = ["home", "away"] if args.us == "both" else [args.us]
    total = 0
    for us in sides:
        m = load_match(args.data, args.match, us=us)
        for pat in prog.patterns:
            t0 = time.time()
            try:
                res = run_pattern(m, prog, pat)
            except NeedsTracking as e:
                print(f"{pat.name} (US = {m.us.name}): not run on StatsBomb: {e}")
                continue
            except EvalErr as e:
                print(f"{pat.name} (US = {m.us.name}): error: {e}")
                return 1
            n_true = sum(r.truth is True for r in res)
            print(f"{pat.name} (US = {m.us.name}): {len(res)} matches, {n_true} true, "
                  f"{len(res) - n_true} unknown  [{time.time() - t0:.1f} s]")
            for r in res[: args.limit]:
                tv = "true   " if r.truth is True else "unknown"
                clip = f"{fmt_t(r.clip[0], r.clip[1])} - {r.clip[2] // 60:02.0f}:{r.clip[2] % 60:04.1f}" if r.clip else "-"
                steps = ", ".join(
                    f"{k}=" + (f"[{len(v)}]" if isinstance(v, list) else f"#{v.seq}")
                    for k, v in r.bindings.items())
                print(f"   {tv}  {clip}   {steps}")
            if len(res) > args.limit:
                print(f"   ... {len(res) - args.limit} more")
            total += len(res)
    return 0


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="pitchql")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="parse and type-check query files")
    c.add_argument("files", nargs="+")
    c.add_argument("--include", action="append", help="extra library file")
    r = sub.add_parser("run", help="run a query on one StatsBomb match")
    r.add_argument("file")
    r.add_argument("--data", default="data/statsbomb")
    r.add_argument("--match", type=int, default=3795506)
    r.add_argument("--us", default="both", help="home, away or both (D-003)")
    r.add_argument("--include", action="append", help="extra library file")
    r.add_argument("--limit", type=int, default=10, help="matches to print per run")
    a = ap.parse_args(argv)
    return cmd_check(a) if a.cmd == "check" else cmd_run(a)


if __name__ == "__main__":
    sys.exit(main())
