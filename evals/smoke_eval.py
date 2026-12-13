"""Smoke eval: does markitdown output beat what an agent improvises today?

Variants per document:
  naive       - unzip the OOXML and strip tags (what agents typically improvise with zipfile + regex)
  markitdown  - markitdown default output
  md+img      - markitdown output plus the document's images attached (only for models passed to --vision)

Usage:
  set OPENROUTER_API_KEY=...
  python evals/smoke_eval.py --models anthropic/claude-haiku-5.5 deepseek/deepseek-v4-flash-0731 \
      --vision anthropic/claude-haiku-5.5
Writes evals/results/smoke.json and evals/results/smoke.md.
"""

import argparse
import base64
import json
import os
import re
import sys
import time
import zipfile
from pathlib import Path

import requests
from markitdown import MarkItDown

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "gen"))
from generate import generate  # noqa: E402

OOXML_PARTS = re.compile(r"^(word/document|ppt/slides/slide\d+|xl/sharedStrings|xl/worksheets/sheet\d+)\.xml$")
SYSTEM = "Answer the question using only the document. Reply with the answer only, no explanation."


def naive_extract(path):
    with zipfile.ZipFile(path) as z:
        names = sorted((n for n in z.namelist() if OOXML_PARTS.match(n)),
                       key=lambda n: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", n)])
        xml = " ".join(z.read(n).decode("utf-8", "replace") for n in names)
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", xml)).strip()


def markitdown_extract(path):
    return MarkItDown(enable_plugins=False).convert_local(str(path)).markdown


def media_images(path):
    """Embedded images as data URLs: what doclens will save to assets/ for the agent to open."""
    with zipfile.ZipFile(path) as z:
        names = sorted(n for n in z.namelist() if re.match(r"^(word|ppt|xl)/media/.+\.(png|jpe?g)$", n, re.I))
        return [f"data:image/{n.rsplit('.', 1)[1].lower().replace('jpg', 'jpeg')};base64,"
                + base64.b64encode(z.read(n)).decode() for n in names]


VARIANTS = {"naive": naive_extract, "markitdown": markitdown_extract, "md+img": markitdown_extract}
IMAGE_VARIANTS = {"md+img"}


def norm(s):
    return re.sub(r"[^a-z0-9.]", "", s.lower())


MONTHS = {m: i for i, m in enumerate(
    ["january", "february", "march", "april", "may", "june", "july", "august",
     "september", "october", "november", "december"], 1)}


def normalize(text, drop_thousands=True):
    """Format-only rewrites, applied to answer and reply alike (found as false misses in the with/without comparison):
    "$12,900" -> "12900", "18.90" -> "18.9", "March 3, 2026" -> "2026-03-03", "1.5×" -> "1.5x",
    and "folder.7" -> "folder. 7" (agent narration glued to the answer; digits before "." are kept,
    so decimals stay intact)."""
    t = re.sub(r"\s+", " ", text.strip().lower()).replace("\u00d7", "x").replace("*", "")
    t = re.sub(r"([a-z)])\.(?=[^\s.])", r"\1. ", t)
    t = re.sub(r"\$\s?(?=\d)", "", t)
    if drop_thousands:
        t = re.sub(r"(?<=\d),(?=\d{3}(?!\d))", "", t)
    t = re.sub(r"(?<![\d.])(\d+)\.(\d*?)0+(?![\d.])", lambda m: m[1] + ("." + m[2] if m[2] else ""), t)
    month = "|".join(MONTHS)
    t = re.sub(rf"\b({month}) (\d{{1,2}}),? (\d{{4}})\b",
               lambda m: f"{m[3]}-{MONTHS[m[1]]:02d}-{int(m[2]):02d}", t)
    return t


def matches(answer, reply):
    """Whole-token match, so "4" is not found in "14" or "4.7", but "4.7" is found in "$4.7M".
    Both sides go through normalize() first. Accepts everything matches_strict accepts."""
    ans = normalize(answer)
    a = re.escape(ans).replace(r"\ ", r"\s*")
    pre = r"(?<![\w.])"
    post = r"(?!\d|\.\d)" if ans[-1].isdigit() else r"(?![a-z])"
    # also try with thousands separators kept: "210" in a table of k EUR read back as "EUR210,000"
    # was accepted by the original strict checker and stays accepted, so this one is a strict superset of it
    return any(re.search(pre + a + post, normalize(reply, drop)) is not None for drop in (True, False))


def matches_strict(answer, reply):
    """The original strict checker, kept so earlier results can be compared like for like."""
    a = re.escape(re.sub(r"\s+", " ", answer.strip().lower())).replace(r"\ ", r"\s*")
    pre = r"(?<![\w.])"
    post = r"(?!\d|\.\d)" if answer.strip()[-1].isdigit() else r"(?![a-z])"
    return re.search(pre + a + post, re.sub(r"\s+", " ", reply.lower())) is not None


def ask(model, document, question, key, images=()):
    text = f"<document>\n{document}\n</document>\n\nQuestion: {question}"
    content = [{"type": "text", "text": text}] + [{"type": "image_url", "image_url": {"url": u}} for u in images]
    payload = {
        "model": model,
        "temperature": 0,
        "max_tokens": 4000,  # reasoning models spend tokens thinking; a low cap returns empty answers
        "usage": {"include": True},
        "messages": [
            {"role": "system", "content": SYSTEM},
            {"role": "user", "content": content if images else text},
        ],
    }
    for attempt in range(4):
        r = requests.post("https://openrouter.ai/api/v1/chat/completions",
                          headers={"Authorization": f"Bearer {key}"}, json=payload, timeout=120)
        if r.status_code in (429, 500, 502, 503, 504) and attempt < 3:
            time.sleep(2 ** attempt)
            continue
        break
    r.raise_for_status()
    body = r.json()
    usage = body.get("usage", {})
    choice = body["choices"][0]
    return (choice["message"]["content"] or "", usage.get("prompt_tokens", 0), usage.get("cost", 0.0),
            choice.get("finish_reason"))


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--models", nargs="+", required=True)
    p.add_argument("--vision", nargs="*", default=[], help="models that also get the md+img variant")
    p.add_argument("--data", default=str(ROOT / "data"))
    args = p.parse_args()
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        sys.exit("OPENROUTER_API_KEY is not set")

    answers = generate(args.data)
    docs = {a["doc"] for a in answers}
    texts = {(d, v): fn(Path(args.data) / d) for d in docs for v, fn in VARIANTS.items()}
    images = {d: media_images(Path(args.data) / d) for d in docs}

    rows = []
    for model in args.models:
        for v in VARIANTS:
            if v in IMAGE_VARIANTS and model not in args.vision:
                continue
            for a in answers:
                imgs = images[a["doc"]] if v in IMAGE_VARIANTS else ()
                try:
                    reply, tokens, cost, finish = ask(model, texts[(a["doc"], v)], a["question"], key, imgs)
                    error = None
                except requests.RequestException as e:
                    reply, tokens, cost, finish, error = "", 0, 0.0, None, str(e)
                ok = matches(a["answer"], reply)
                rows.append({**a, "model": model, "variant": v, "reply": reply, "correct": ok,
                             "prompt_tokens": tokens, "cost": cost, "finish_reason": finish, "error": error})
                print(f"{model:40} {v:10} {a['id']:22} {'OK ' if ok else 'BAD'} {reply[:60]!r}")

    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    (out / "smoke.json").write_text(json.dumps(rows, indent=2), encoding="utf-8")
    (out / "smoke.md").write_text(report(rows), encoding="utf-8")
    print(report(rows))


def report(rows):
    tags = sorted({r["tag"] for r in rows})
    lines = ["| model | variant | accuracy | " + " | ".join(tags) + " | avg prompt tokens | cost $ | failed calls |",
             "|---|---|---|" + "---|" * len(tags) + "---|---|---|"]
    for model in dict.fromkeys(r["model"] for r in rows):
        for v in VARIANTS:
            all_rs = [r for r in rows if r["model"] == model and r["variant"] == v]
            if not all_rs:
                continue
            rs = [r for r in all_rs if not r["error"]]  # a failed call says nothing about the model's accuracy
            acc = lambda xs: f"{sum(x['correct'] for x in xs)}/{len(xs)}" if xs else "-"  # noqa: E731
            per_tag = [acc([r for r in rs if r["tag"] == t]) for t in tags]
            avg_tok = sum(r["prompt_tokens"] for r in rs) // max(len(rs), 1)
            cost = sum(r["cost"] or 0 for r in all_rs)
            lines.append(f"| {model} | {v} | {acc(rs)} | " + " | ".join(per_tag)
                         + f" | {avg_tok} | {cost:.4f} | {len(all_rs) - len(rs)} |")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    main()
