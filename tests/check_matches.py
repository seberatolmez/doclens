"""Checks for the eval answer checker (evals/smoke_eval.py: normalize + matches).

Run: python tests/check_matches.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "evals"))
from smoke_eval import matches  # noqa: E402

CASES = [  # (answer, reply, expected) - the true cases are false misses found in the with/without comparison runs
    ("18.9", "18.90", True),
    ("12900", "$12,900 per year (USD).", True),
    ("2026-03-03", "March 3, 2026", True),
    ("1.5x", "at 1.5× the outage ratio", True),
    ("7", "I'll look at the files in the current folder.7", True),
    ("Slack #payments-oncall", "let me look at it.Slack #payments-oncall", True),
    ("6035", "**6,035**", True),
    ("2026-03-30", "March 30, 2026.", True),
    ("4.7", "$4.7M", True),
    ("90", "90/s", True),
    ("25 MB", "25 MB", True),
    ("210", "**\u20ac210,000**", True),  # table in k EUR; the original strict checker accepted it too
    ("4", "14", False),
    ("4", "4.7", False),
    ("7", "0.7", False),
    ("31", "27", False),
    ("ANK", "Warehouse BANK", False),
    ("18.9", "118.90", False),
    ("12900", "129,000", False),
    ("2026-03-03", "March 3, 2025", False),
    ("1.5x", "15x", False),
    ("North", "Northeast", False),
]

bad = [(a, r, e) for a, r, e in CASES if matches(a, r) != e]
for a, r, e in bad:
    print(f"FAIL expected {e}: answer={a!r} reply={r!r}")
print(f"{len(CASES) - len(bad)}/{len(CASES)} ok")
sys.exit(1 if bad else 0)
