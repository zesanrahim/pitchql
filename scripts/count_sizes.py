"""Count lines and tokens of each pattern's specification (comments and blank lines excluded).

    python3 scripts/count_sizes.py

Tokens: words (letters, digits, underscore) and single symbols. Strings count as their
characters, so treat tokens as a rough measure. PitchQL files may begin with a header comment.
"""
import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = ["P01", "P03", "P05", "P09", "P13", "P27"]
TOKEN = re.compile(r"\w+|[^\w\s]")


def strip(text, kind):
    if kind == "py":
        doc = ast.get_docstring(ast.parse(text), clean=False)
        if doc is not None:
            text = text.replace(text[text.index('"""'):text.index('"""', text.index('"""') + 3) + 3], "", 1)
        marker = "#"
    elif kind == "java":
        text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
        marker = "//"
    else:
        marker = "--"
    lines = []
    for line in text.splitlines():
        if marker in line:
            line = line[:line.index(marker)]
        if line.strip():
            lines.append(line)
    return lines


def size(path, kind):
    lines = strip(path.read_text(), kind)
    return len(lines), sum(len(TOKEN.findall(l)) for l in lines)


def main():
    files = {"PitchQL": ("queries/{}.pql", "sql"), "pandas": ("baselines/{}_pandas.py", "py"),
             "MATCH_RECOGNIZE": ("baselines/{}_match_recognize.sql", "sql"),
             "FlinkCEP": ("baselines/{}_flinkcep.java", "java")}
    print("pattern  " + "  ".join(f"{k:>16}" for k in files))
    for p in PATTERNS:
        cells = []
        for pattern, kind in files.values():
            path = ROOT / pattern.format(p)
            cells.append("%d / %d" % size(path, kind) if path.exists() else "missing")
        print(f"{p:8} " + "  ".join(f"{c:>16}" for c in cells))


if __name__ == "__main__":
    sys.exit(main())
