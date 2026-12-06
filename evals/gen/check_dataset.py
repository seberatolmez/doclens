"""Validate the generated eval set (run after generate.py).

Checks answers.json against the requirements of the M5 dataset:
- >= 40 distinct docs, >= 120 questions, unique ids
- every doc file exists, every tag is known
- >= 12 image questions, >= 6 notes questions
- for text/table/structure/notes: the answer appears in the markitdown conversion (whole-token match)
- for image: the answer does NOT appear there (otherwise it is not image-only)
- no answer is given away by its own question

Usage: python evals/gen/check_dataset.py [data_dir]   (default: evals/data)
Exits non-zero and prints every violation.
"""

import json
import sys
from pathlib import Path

from markitdown import MarkItDown

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from smoke_eval import matches  # noqa: E402  - same whole-token scoring the evals use, so "4" is not found in "14"

TAGS = {"text", "table", "image", "structure", "notes"}
MIN_DOCS, MIN_QUESTIONS, MIN_IMAGE, MIN_NOTES = 40, 120, 12, 6
TEXT_TAGS = {"text", "table", "structure", "notes"}


def main():
    data = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).resolve().parents[1] / "data"
    answers = json.loads((data / "answers.json").read_text(encoding="utf-8"))
    problems = []

    docs = {a["doc"] for a in answers}
    if len(docs) < MIN_DOCS:
        problems.append(f"only {len(docs)} distinct docs (need >= {MIN_DOCS})")
    if len(answers) < MIN_QUESTIONS:
        problems.append(f"only {len(answers)} questions (need >= {MIN_QUESTIONS})")
    seen = set()
    for a in answers:
        if a["id"] in seen:
            problems.append(f"duplicate id: {a['id']}")
        seen.add(a["id"])
    for a in answers:
        if not (data / a["doc"]).is_file():
            problems.append(f"{a['id']}: doc file missing: {a['doc']}")
        if a["tag"] not in TAGS:
            problems.append(f"{a['id']}: unknown tag: {a['tag']}")
    image = sum(a["tag"] == "image" for a in answers)
    notes = sum(a["tag"] == "notes" for a in answers)
    if image < MIN_IMAGE:
        problems.append(f"only {image} image questions (need >= {MIN_IMAGE})")
    if notes < MIN_NOTES:
        problems.append(f"only {notes} notes questions (need >= {MIN_NOTES})")

    texts = {}
    md = MarkItDown(enable_plugins=False)
    for doc in sorted(docs):
        p = data / doc
        if not p.is_file():
            continue
        try:
            texts[doc] = md.convert_local(str(p)).markdown
        except Exception as e:  # noqa: BLE001 - any conversion failure is a violation
            problems.append(f"{doc}: markitdown conversion failed: {e}")

    for a in answers:
        text = texts.get(a["doc"])
        if text is None:
            continue
        if a["tag"] in TEXT_TAGS:
            # counting questions have derived answers that are not literally in the text
            if "answer with a number" not in a["question"].lower() and not matches(a["answer"], text):
                problems.append(f"{a['id']}: answer {a['answer']!r} not found in markitdown text")
        elif a["tag"] == "image" and matches(a["answer"], text):
            problems.append(f"{a['id']}: image answer {a['answer']!r} also appears in markitdown text")
        if matches(a["answer"], a["question"]):
            problems.append(f"{a['id']}: answer {a['answer']!r} is given away by the question")

    for p in problems:
        print(f"VIOLATION: {p}")
    if problems:
        sys.exit(1)
    tags = {t: sum(a["tag"] == t for a in answers) for t in TAGS}
    print(f"OK: {len(docs)} docs, {len(answers)} questions, tags: "
          + ", ".join(f"{t}={n}" for t, n in sorted(tags.items())))


if __name__ == "__main__":
    main()
