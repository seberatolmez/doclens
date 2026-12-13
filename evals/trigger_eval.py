"""Trigger eval: does an agent with the doclens skill actually convert office docs unprompted?

Per question: fresh scratch dir with the data docs + the skill installed project-scope,
then `opencode run --format json --auto` headless. Fresh dir per run, so a .doclens
output can only exist if the agent produced it.

Modes: none (baseline, no doclens at all), skill (skill only), hook (skill + nudge plugin).

Usage:
  python evals/trigger_eval.py --model opencode-go/deepseek-v4.1-flash [--hook]
      single pass over every doc; writes evals/results/trigger.json or trigger_hook.json.
  python evals/trigger_eval.py --model opencode-go/glm-5.3-flash --mode none --repeats 3 --jobs 4 --out comparison
      with/without comparison; appends one JSON line per run to evals/results/comparison/<model>__<mode>.jsonl and
      resumes from it (finished question/repeat pairs are skipped), then writes the .md report.
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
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
    if hook:  # the nudge plugin, which runs the skill's script at prompt time
        plug = scratch / ".opencode" / "plugins"
        plug.mkdir(parents=True)
        shutil.copy2(ROOT.parent / "adapters" / "opencode" / "doclens.js", plug / "doclens.js")


def run_agent(scratch, model, question):
    prompt = ("The files for this task are in the current folder. "
              f"Question: {question} Reply with the answer only, no explanation.")
    # --standalone: opencode >= 2.5 attaches `run` to a shared background service by default;
    # parallel runs from different folders then stall there. A private server per run keeps
    # runs isolated and loads the scratch dir's project plugins.
    proc = subprocess.Popen(
        ["opencode", "run", "--standalone", "--format", "json", "--auto", "--model", model, prompt],
        cwd=scratch, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
        errors="replace", shell=True)  # shell: opencode is a .cmd shim on Windows
    try:
        out, err = proc.communicate(timeout=RUN_TIMEOUT)
    except subprocess.TimeoutExpired:
        # shell=True: killing the shell leaves opencode running and holding the pipes, so kill the tree
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True)
        else:
            proc.kill()
        proc.communicate()
        raise
    proc.stdout, proc.stderr = out, err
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
        if t == "text":  # one part per step; joined with a newline so narration and answer stay apart
            reply += ("\n" if reply else "") + part.get("text", "")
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


def run_one(a, rep, docs, runs_root, model, mode, keep, scope="all"):
    scratch = runs_root / f"{a['id'].replace('#', '_').replace('/', '_')}_r{rep}"
    scratch.mkdir(parents=True)
    for d in docs:
        if scope == "all" or d.name == a["doc"]:
            shutil.copy2(d, scratch / d.name)
    if mode != "none":
        install_skill(scratch, mode == "hook")
    t0 = time.time()
    try:
        res = run_agent(scratch, model, a["question"])
    except subprocess.TimeoutExpired:
        res = {"reply": "", "tools": [], "tokens": 0, "cost": 0.0, "error": f"timeout {RUN_TIMEOUT}s"}
    conv = converted(scratch)
    ok = matches(a["answer"], res["reply"]) if not res["error"] else False
    if not keep:
        shutil.rmtree(scratch, ignore_errors=True)
    return {**a, **res, "rep": rep, "mode": mode, "model": model, "converted": bool(conv),
            "paths": conv, "correct": ok, "seconds": round(time.time() - t0)}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--model", default="opencode-go/deepseek-v4.1-flash")
    p.add_argument("--data", default=str(ROOT / "data"))
    p.add_argument("--mode", choices=["none", "skill", "hook"], default="skill",
                   help="none = baseline without doclens, skill = skill only, hook = skill + nudge plugin")
    p.add_argument("--hook", action="store_true", help="same as --mode hook")
    p.add_argument("--limit", type=int, help="first N questions only (probe runs)")
    p.add_argument("--repeats", type=int, default=1)
    p.add_argument("--jobs", type=int, default=1, help="parallel headless runs")
    p.add_argument("--out", help="results subfolder for resumable .jsonl runs (e.g. comparison)")
    p.add_argument("--scope", choices=["all", "target"], default="all",
                   help="all = every doc in the folder; target = only the question's doc (with "
                        "40 docs, questions like 'the revenue chart' become ambiguous across files)")
    p.add_argument("--keep", action="store_true", help="keep scratch dirs (default: kept only without --out)")
    args = p.parse_args()
    mode = "hook" if args.hook else args.mode

    answers = json.loads((ROOT / "data" / "answers.json").read_text(encoding="utf-8"))
    if args.limit:
        answers = answers[:args.limit]
    data = Path(args.data)
    docs = sorted(f for f in data.iterdir() if f.suffix.lower() in (".docx", ".xlsx", ".pptx", ".pdf", ".epub"))
    runs_root = ROOT / "results" / "trigger_runs" / f"{time.strftime('%H%M%S')}-{os.getpid()}"
    runs_root.mkdir(parents=True, exist_ok=True)
    keep = args.keep or not args.out

    rows, log = [], None
    if args.out:
        out_dir = ROOT / "results" / args.out
        out_dir.mkdir(parents=True, exist_ok=True)
        stem = f"{args.model.split('/')[-1]}__{mode}" + ("" if args.scope == "all" else f"__{args.scope}")
        log = out_dir / f"{stem}.jsonl"
        if log.exists():
            rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines() if line.strip()]
            rows = [r for r in rows if not r["error"]]  # errored runs are retried
            log.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
    done = {(r["id"], r["rep"]) for r in rows}
    todo = [(a, rep) for rep in range(1, args.repeats + 1) for a in answers if (a["id"], rep) not in done]
    print(f"{args.model} mode={mode}: {len(done)} done, {len(todo)} to run, jobs={args.jobs}")

    lock = threading.Lock()
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        futs = [pool.submit(run_one, a, rep, docs, runs_root, args.model, mode, keep, args.scope) for a, rep in todo]
        for i, f in enumerate(as_completed(futs), 1):
            r = f.result()
            with lock:
                rows.append(r)
                if log:
                    with log.open("a", encoding="utf-8") as fh:
                        fh.write(json.dumps(r) + "\n")
                print(f"[{i}/{len(todo)}] r{r['rep']} {r['id']:22} conv={r['converted']!s:5} ok={r['correct']!s:5} "
                      f"tools={len(r['tools']):2} {r['seconds']:4}s {r['reply'][:40]!r}"
                      + (f" ERR {r['error'][:80]!r}" if r["error"] else ""), flush=True)

    rows.sort(key=lambda r: (r.get("rep", 1), [a["id"] for a in answers].index(r["id"])
                             if r["id"] in {a["id"] for a in answers} else 0))
    if log:
        md = log.with_suffix(".md")
        md.write_text(comparison_report(rows, args.model, mode), encoding="utf-8")
        print(); print(comparison_report(rows, args.model, mode))
        return
    out = ROOT / "results"
    name = "trigger_hook" if mode == "hook" else "trigger"
    (out / f"{name}.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    (out / f"{name}.md").write_text(report(rows, args.model, mode == "hook"), encoding="utf-8")
    print()
    print(report(rows, args.model, mode == "hook"))


def comparison_report(rows, model, mode):
    """Accuracy per repeat (errors count as wrong), per tag, and agent effort."""
    reps = sorted({r["rep"] for r in rows})
    lines = [f"# With/without doclens - {model} - mode {mode}", "",
             f"Runs: {len(rows)} | repeats: {len(reps)} | errors: {sum(bool(r['error']) for r in rows)}", "",
             "| repeat | questions | correct | accuracy | converted | avg tool calls | avg tokens | avg s |",
             "|---|---|---|---|---|---|---|---|"]
    for rep in reps:
        rr = [r for r in rows if r["rep"] == rep]
        n = len(rr)
        lines.append(f"| {rep} | {n} | {sum(r['correct'] for r in rr)} | {sum(r['correct'] for r in rr) / n:.1%} "
                     f"| {sum(r['converted'] for r in rr)} | {sum(len(r['tools']) for r in rr) / n:.2f} "
                     f"| {sum(r['tokens'] for r in rr) / n:,.0f} | {sum(r['seconds'] for r in rr) / n:.1f} |")
    lines += ["", "| tag | runs | accuracy |", "|---|---|---|"]
    for tag in sorted({r["tag"] for r in rows}):
        rr = [r for r in rows if r["tag"] == tag]
        lines.append(f"| {tag} | {len(rr)} | {sum(r['correct'] for r in rr) / len(rr):.1%} |")
    tools = {}
    for r in rows:
        for t in r["tools"]:
            tools[t] = tools.get(t, 0) + 1
    lines += ["", "Tool calls by name: " + ", ".join(f"{k} {v}" for k, v in sorted(tools.items(), key=lambda x: -x[1])), ""]
    if any(r["error"] for r in rows):
        lines += ["Errors:", *[f"- r{r['rep']} {r['id']}: {r['error'][:120]}" for r in rows if r["error"]], ""]
    return "\n".join(lines)


def report(rows, model, hook=False):
    ok = [r for r in rows if not r["error"]]
    n = len(rows)
    conv = sum(r["converted"] for r in rows)
    acc = sum(r["correct"] for r in ok)
    tools = sorted({t for r in rows for t in r["tools"]})
    skill_loads = sum("skill" in r["tools"] for r in rows)
    lines = [
        f"# Trigger eval - {model} - " + ("skill + hook" if hook else "skill only, no hook"),
        "",
        f"Runs: {n} | converted: {conv}/{n} ({conv / n:.0%}) | correct: {acc}/{len(ok)} | "
        f"runs that loaded the skill: {skill_loads}/{n}",
        "Target: conversion rate >= 90% with the hook." if hook else
        "Decision rule: conversion rate < 90% -> add an OpenCode nudge hook.",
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
