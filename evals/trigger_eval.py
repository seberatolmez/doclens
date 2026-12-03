"""Trigger eval (M3): does an agent with the doclens skill actually convert office docs unprompted?

Per question: fresh scratch dir with the data docs + the skill installed project-scope,
then `opencode run --format json --auto` headless. Fresh dir per run, so a .doclens
output can only exist if the agent produced it.

Usage:
  set OPENROUTER_API_KEY=...        (opencode provider auth; key kept in env for parity with M1)
  python evals/trigger_eval.py --model opencode-go/deepseek-v4.1-flash [--hook]
Writes evals/results/trigger.json (skill only) or trigger_hook.json (skill + M4 plugin).
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from smoke_eval import matches  # noqa: E402

RUN_TIMEOUT = 300  # s per headless run


def install_skill(scratch, hook=False):
    """Project-scope copy of the skill: SKILL.md + the script only."""
    dst = scratch / ".opencode" / "skills" / "doclens"
    (dst / "scripts").mkdir(parents=True)
    shutil.copy2(ROOT.parent / "skill" / "SKILL.md", dst / "SKILL.md")
    shutil.copy2(ROOT.parent / "skill" / "scripts" / "doclens.py", dst / "scripts" / "doclens.py")
    if hook:  # the M4 nudge plugin, which runs the skill's script at prompt time
        plug = scratch / ".opencode" / "plugins"
        plug.mkdir(parents=True)
        shutil.copy2(ROOT.parent / "adapters" / "opencode" / "doclens.js", plug / "doclens.js")


def run_agent(scratch, model, question):
    prompt = ("The files for this task are in the current folder. "
              f"Question: {question} Reply with the answer only, no explanation.")
    proc = subprocess.run(
        ["opencode", "run", "--format", "json", "--auto", "--model", model, prompt],
        cwd=scratch, capture_output=True, text=True, encoding="utf-8", errors="replace",
        timeout=RUN_TIMEOUT, shell=True)  # shell: opencode is a .cmd shim on Windows
    reply, tools, tokens, cost, error = "", [], 0, 0.0, None
    if proc.returncode != 0:
        error = (proc.stderr or proc.stdout or "")[-300:]
    for line in (proc.stdout or "").splitlines():
        if not line.startswith("{"):
            continue
        try:
            ev = json.loads(line)
        except ValueError:
            continue
        part = ev.get("part", {})
        t = part.get("type", "")
        if t == "text":
            reply += part.get("text", "")
        elif t == "tool":
            tools.append(part.get("tool") or part.get("state", {}).get("tool") or "?")
        elif t == "step-finish":
            tk = part.get("tokens", {})
            tokens += tk.get("input", 0) + tk.get("output", 0) + tk.get("reasoning", 0) \
                + tk.get("cache", {}).get("read", 0) + tk.get("cache", {}).get("write", 0)
            cost += part.get("cost", 0) or 0
    if error is None and not reply:
        error = f"no text reply; stderr: {(proc.stderr or '')[-200:]}"
    return {"reply": reply.strip(), "tools": tools, "tokens": tokens, "cost": cost, "error": error}


def converted(scratch):
    return sorted(str(p.relative_to(scratch)) for p in scratch.glob(".doclens/*/*.md") if p.stat().st_size)


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="opencode-go/deepseek-v4.1-flash")
    p.add_argument("--data", default=str(ROOT / "data"))
    p.add_argument("--hook", action="store_true", help="install the M4 doclens plugin beside the skill")
    p.add_argument("--limit", type=int, help="first N questions only (probe runs)")
    args = p.parse_args()

    answers = json.loads((ROOT / "data" / "answers.json").read_text(encoding="utf-8"))
    if args.limit:
        answers = answers[:args.limit]
    data = Path(args.data)
    docs = sorted(f for f in data.iterdir() if f.suffix.lower() in (".docx", ".xlsx", ".pptx", ".pdf", ".epub"))
    runs_root = ROOT / "results" / "trigger_runs" / f"{time.strftime('%H%M%S')}-{os.getpid()}"
    runs_root.mkdir(parents=True, exist_ok=True)

    rows = []
    for i, a in enumerate(answers, 1):
        scratch = runs_root / a["id"].replace("#", "_").replace("/", "_")
        scratch.mkdir(parents=True)
        for d in docs:
            shutil.copy2(d, scratch / d.name)
        install_skill(scratch, args.hook)

        t0 = time.time()
        res = run_agent(scratch, args.model, a["question"])
        conv = converted(scratch)
        ok = matches(a["answer"], res["reply"]) if not res["error"] else False
        rows.append({**a, **res, "converted": bool(conv), "paths": conv, "correct": ok,
                     "seconds": round(time.time() - t0)})
        r = rows[-1]
        print(f"[{i}/{len(answers)}] {a['id']:22} conv={r['converted']!s:5} ok={ok!s:5} "
              f"tools={len(r['tools']):2} {r['seconds']:4}s {r['reply'][:50]!r}")

    out = ROOT / "results"
    name = "trigger_hook" if args.hook else "trigger"
    (out / f"{name}.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    (out / f"{name}.md").write_text(report(rows, args.model, args.hook), encoding="utf-8")
    print()
    print(report(rows, args.model, args.hook))


def report(rows, model, hook=False):
    ok = [r for r in rows if not r["error"]]
    n = len(rows)
    conv = sum(r["converted"] for r in rows)
    acc = sum(r["correct"] for r in ok)
    tools = sorted({t for r in rows for t in r["tools"]})
    skill_loads = sum("skill" in r["tools"] for r in rows)
    lines = [
        f"# Trigger eval (M4) - {model} - " + ("skill + hook" if hook else "skill only, no hook"),
        "",
        f"Runs: {n} | converted: {conv}/{n} ({conv / n:.0%}) | correct: {acc}/{len(ok)} | "
        f"runs that loaded the skill: {skill_loads}/{n}",
        "Exit criterion (plan 7/M4): conversion rate >= 90% with the hook." if hook else
        "Decision rule (plan 6.4): conversion rate < 90% -> build the OpenCode nudge hook in M4.",
        "",
        "| question | converted | correct | tool calls | tools used | s |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        lines.append(f"| {r['id']} | {r['converted']} | {r['correct']} | {len(r['tools'])} "
                     f"| {','.join(r['tools'])[:40] or '-'} | {r['seconds']} |")
    lines += ["", f"Tool names seen: {', '.join(tools) or 'none'}",
              f"Total tokens: {sum(r['tokens'] for r in rows):,} | total cost: ${sum(r['cost'] for r in rows):.4f}",
              ""]
    if any(r["error"] for r in rows):
        lines += ["Errors:", *[f"- {r['id']}: {r['error']}" for r in rows if r["error"]], ""]
    return "\n".join(lines)


if __name__ == "__main__":
    main()
