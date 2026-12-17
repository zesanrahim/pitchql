"""D-064 coverage: how many corpus patterns count as "expressed".

A pattern counts when it passes `pitchql check` (criteria 1) and its checked_by.status is
"agreed" (criteria 2-4 as read by the second person). Pending and disagreed do not count.

  python3 scripts/expressed_coverage.py
"""
import subprocess
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    corpus = yaml.safe_load((ROOT / "corpus" / "corpus_2.yaml").read_text(encoding="utf-8"))
    pats = [p for p in corpus["patterns"] if p["split"] == "design"]
    counts = {"agreed": 0, "pending": 0, "disagreed": 0}
    counted, not_counted = [], []
    for p in pats:
        q = ROOT / "queries" / f"{p['id']}.pql"
        ok = subprocess.run([sys.executable, "-m", "pitchql", "check", str(q)],
                            cwd=ROOT, capture_output=True).returncode == 0
        c = p.get("checked_by", {"checker": "?", "status": "pending"})
        counts[c["status"]] += 1
        (counted if ok and c["status"] == "agreed" else not_counted).append(
            f"{p['id']} ({'checks' if ok else 'FAILS check'}; {c['checker']}: {c['status']})")
    n = len(pats)
    print(f"design patterns: {n}")
    print(f"expressed (checks + agreed): {len(counted)} / {n} = {len(counted) / n:.0%}  (target 90%)")
    print(f"checker status: {counts}")
    for line in not_counted:
        print("  not counted:", line)
    return 0 if len(counted) / n >= 0.9 else 1


if __name__ == "__main__":
    sys.exit(main())
