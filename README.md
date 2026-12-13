# doclens

**Coding agents read your `.docx` the hard way: unzip it, dump the XML, hunt for the chart. doclens hands them
Markdown and the images instead. Same answers, about half the tool calls and 40% fewer tokens.**

A portable agent skill for Claude Code, Codex and OpenCode, with an OpenCode plugin; the numbers below are measured in OpenCode.

> Status: eval-driven. Core script, skill and the OpenCode nudge plugin are in; Claude Code and Codex adapters wait for trigger measurements on machines that have them.

![The same question about a chart in a .pptx, answered with and without doclens](docs/demo.gif)

*Same model (deepseek-v4.1-flash on OpenCode Go), same question about a chart inside a `.pptx`. Without doclens the
agent unzips the deck and reads raw XML; with doclens it reads the converted Markdown and the extracted image. One
real run, 2x speed; averages over 1,440 runs are [below](#the-same-agent-with-and-without-doclens-40-docs-120-questions-3-repeats).*

## The problem

Agents are handed specs in `.docx`, test data in `.xlsx`, decks in `.pptx` and papers in `.pdf`. An agent with a shell
usually gets there anyway: it unzips the file, dumps XML or writes a throwaway `python-pptx` script, then goes looking
for the chart. That works, but it costs extra turns and tokens on every question. Without that improvisation, a plain
text extraction loses whatever lives inside images (see the smoke results below).

## What it does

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

### Smoke results (5 docs, 15 questions)

| model | naive unzip+strip | markitdown | markitdown + images |
|---|---|---|---|
| anthropic/claude-haiku-5.5 | 11/15 | 13/15 | **15/15** |
| deepseek/deepseek-v4-flash-0731 (text-only) | 10/15 | 13/15 | n/a |

- Text conversion alone is only a small win over what an agent improvises. Speaker notes and sheet names are where naive extraction loses.
- **Facts inside images: 0/2 for every text-only variant, 2/2 once images are attached.** Agents with a shell close this gap themselves by extracting the image, at a cost in
  tool calls and tokens (see the comparison below).
- 15 questions is a small sample: the naive score moved by one point between identical runs. The comparison below uses a larger set.

### Trigger eval (15 questions, OpenCode headless, same model both variants)

| variant | converted | correct | avg tool calls |
|---|---|---|---|
| skill only | 12/15 (80%) | 15/15 | 3.4 |
| skill + nudge plugin | 15/15 | 15/15 | 2.5 |

With the hook the conversion happens at prompt time, so the rate measures that the plugin is installed, not model
choice. The behavioral wins: no unzip improvisation in any run, fewer turns, and the three skill-only misses now read
real Markdown (images, notes and scanned warnings intact).

### The same agent with and without doclens (40 docs, 120 questions, 3 repeats)

OpenCode 2.5.1 headless, open-weight models on OpenCode Go, one fresh folder per run holding only the question's
document. `none` = no doclens installed, `hook` = skill + nudge plugin. 1,440 runs, 0 errors.

| model | variant | correct | avg tool calls | tool calls on image questions | avg tokens | avg seconds |
|---|---|---|---|---|---|---|
| deepseek-v4.1-flash | none | 360/360 | 2.94 | 5.5 | 55.7k | 19.9 |
| deepseek-v4.1-flash | hook | 360/360 | **1.37** | **2.3** | **33.6k** | 22.7 |
| glm-5.3-flash | none | 358/360 | 2.98 | 5.7 | 56.6k | 17.7 |
| glm-5.3-flash | hook | 359/360 | **1.55** | **3.1** | **34.9k** | 21.0 |

What this says, and what it does not:

- Accuracy is not the win. With a shell, these agents already improvise their way into office files (unzip,
  python, rendering slides to look at a chart) and get the answer. doclens does not make them more right here.
- The win is effort: about half the tool calls (2.3-2.5x fewer on image questions) and about 40% fewer tokens
  for the same answers.
- Wall time goes up by about 3 s per run: the plugin converts at prompt time.
- Tokens are the opencode total (input + output + reasoning + cache reads/writes); cached tokens are billed lower,
  so the cost gap is smaller than the token gap.
- The baseline machine has Python and markitdown installed globally, and tool inputs were not logged, so some
  baseline runs may have used markitdown on their own. A machine without them would likely make the baseline
  worse, not better; not measured.
- Synthetic documents with exact answers. Answers are checked after format normalization (`$12,900` = `12900`,
  `March 3, 2026` = `2026-03-03`); the original strict checker scored the same runs 341-353/360, all of the
  difference being correct answers in another format (`evals/regrade.py`, `tests/check_matches.py`).

Reproduce: `sh evals/run_comparison.sh` (resumable), results in `evals/results/comparison/`.

## License

MIT
