# doclens

**Coding agents can't read your `.docx`. doclens lets them, in Claude Code, Codex and OpenCode.**

> Status: eval-driven. Core script, skill and the OpenCode nudge plugin are in; Claude Code and Codex adapters wait for trigger measurements on machines that have them.

## The problem

Agents are handed specs in `.docx`, test data in `.xlsx`, decks in `.pptx` and papers in `.pdf`. Today they either
fail, guess, or improvise a throwaway `zipfile` + regex script, and every chart or diagram inside the document is
silently lost.

## The plan

One portable [agent skill](https://agentskills.io) built on [markitdown](https://github.com/microsoft/markitdown):

- every office format and PDF to Markdown, cached by content hash
- embedded images saved next to the Markdown, so the agent's own vision model opens them only when needed (no API keys)
- an explicit warning for scanned PDFs instead of empty output
- thin optional hooks per harness, shipped only where evals show the skill alone doesn't trigger reliably

## Core script

```sh
python skill/scripts/doclens.py spec.docx
# spec.docx -> .doclens/bef26fd9228e/spec.docx.md (~101 tokens, 1 images)
# images: .doclens/bef26fd9228e/assets (open one only when the question needs it)
# ...markdown printed inline when short...
```

- Images keep their alt text and position: `![Org chart](assets/img-8f44cd15.png "800x330 px")`
- Cached by content hash. `.doclens/` ignores itself, so your repo stays clean.
- Scanned PDFs get a warning instead of silently returning nothing.
- Local files only (`convert_local`): a path never turns into a URL fetch.

Checks: `python tests/check_doclens.py`

## Install (OpenCode)

```sh
mkdir -p .opencode/skills .opencode/plugins
cp -r skill .opencode/skills/doclens
cp adapters/opencode/doclens.js .opencode/plugins/doclens.js
```

Requires `python` on PATH with `pip install "markitdown[docx,xlsx,pptx,pdf]"`. At every prompt the plugin converts the
office documents in the project folder and points the agent at their Markdown, so the model never has to choose to
convert; on any failure the prompt goes through unchanged and the skill above is the fallback.

## Evals first

We only ship what the numbers justify. The eval set is synthetic with exact answers, including facts that exist
only inside images.

```sh
python -m venv .venv && .venv/Scripts/pip install -r evals/requirements.txt   # or .venv/bin/pip
python tests/selfcheck.py                                                    # ground truth sanity
OPENROUTER_API_KEY=... python evals/smoke_eval.py --models <model-a> <model-b>
```

Results go to `evals/results/`.

### Smoke results (M1: 5 docs, 15 questions)

| model | naive unzip+strip | markitdown | markitdown + images |
|---|---|---|---|
| anthropic/claude-haiku-5.5 | 11/15 | 13/15 | **15/15** |
| deepseek/deepseek-v4-flash-0731 (text-only) | 10/15 | 13/15 | n/a |

- Text conversion alone is only a small win over what an agent improvises. Speaker notes and sheet names are where naive extraction loses.
- **Facts inside images: 0/2 for every text-only variant, 2/2 once images are attached.** That's the gap doclens targets.
- 15 questions is a small sample: the naive score moved by one point between identical runs. M5 uses a larger set.

### Trigger eval (15 questions, OpenCode headless, same model both variants)

| variant | converted | correct | avg tool calls |
|---|---|---|---|
| skill only | 12/15 (80%) | 15/15 | 3.4 |
| skill + nudge plugin | 15/15 | 15/15 | 2.5 |

With the hook the conversion happens at prompt time, so the rate measures that the plugin is installed, not model
choice. The behavioral wins: no unzip improvisation in any run, fewer turns, and the three skill-only misses now read
real Markdown (images, notes and scanned warnings intact).

## License

MIT
