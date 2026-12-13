"""Every query in queries/ must parse and type-check, except those listed below.

The list only shrinks: a listed query that starts passing also fails the test, so remove it then.
Why each one fails: docs/interpreter.md.
"""
import unittest
from pathlib import Path

from pitchql.syntax import SyntaxErr, parse_file
from pitchql.types import check

QUERIES = Path(__file__).resolve().parents[1] / "queries"

NOT_YET_PASSING = set()   # every query passes; list one here only with a reason in docs/interpreter.md


def passes(path: Path) -> bool:
    try:
        return not check(parse_file(path))
    except SyntaxErr:
        return False


class Queries(unittest.TestCase):
    def test_queries_check(self):
        for path in sorted(QUERIES.glob("*.pql")):
            with self.subTest(query=path.stem):
                expected = path.stem not in NOT_YET_PASSING
                self.assertEqual(passes(path), expected,
                                 "remove it from NOT_YET_PASSING" if not expected
                                 else f"run: python3 -m pitchql check queries/{path.name}")


if __name__ == "__main__":
    unittest.main()
