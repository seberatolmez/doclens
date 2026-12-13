"""Regrade saved trigger-eval runs with the current checker, without rerunning the agents.

Usage: python evals/regrade.py [results subfolder, default comparison]
Rewrites each <run>.jsonl in place: `correct` = current checker, `correct_strict` = the original strict one,
then rewrites the matching .md report.
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from smoke_eval import matches, matches_strict  # noqa: E402
from trigger_eval import comparison_report  # noqa: E402

folder = ROOT / "results" / (sys.argv[1] if len(sys.argv) > 1 else "comparison")
for log in sorted(folder.glob("*.jsonl")):
    rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
    for r in rows:
        r["correct_strict"] = matches_strict(r["answer"], r["reply"]) if not r["error"] else False
        r["correct"] = matches(r["answer"], r["reply"]) if not r["error"] else False
    log.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    log.with_suffix(".md").write_text(comparison_report(rows, rows[0]["model"], rows[0]["mode"]), encoding="utf-8")
    n = len(rows)
    print(f"{log.name}: strict {sum(r['correct_strict'] for r in rows)}/{n} -> normalized {sum(r['correct'] for r in rows)}/{n}")
