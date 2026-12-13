"""Check corpus/corpus_2.yaml against corpus/schema.json. Needs pyyaml and jsonschema.

  python3 scripts/check_corpus.py
"""
import json
import sys
from collections import Counter
from pathlib import Path

import jsonschema
import yaml

CORPUS = Path(__file__).resolve().parents[1] / "corpus"


def main() -> int:
    schema = json.loads((CORPUS / "schema.json").read_text(encoding="utf-8"))
    corpus = yaml.safe_load((CORPUS / "corpus_2.yaml").read_text(encoding="utf-8"))
    errs = [f"{'/'.join(map(str, e.path))}: {e.message}"
            for e in jsonschema.Draft202012Validator(schema).iter_errors(corpus)]
    if not errs:
        ids = Counter(p["id"] for p in corpus["patterns"])
        errs = [f"duplicate id {i}" for i, n in ids.items() if n > 1]
    for e in errs:
        print(e)
    if not errs:
        print(f"corpus OK: {len(corpus['patterns'])} patterns")
    return 1 if errs else 0


if __name__ == "__main__":
    sys.exit(main())
