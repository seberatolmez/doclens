#!/usr/bin/env sh
# Baseline (no doclens) vs hook, 2 open-weight models on OpenCode Go, target doc only.
# Resumable: rerun to continue; each repeat finishes for every model/mode before the next starts.
set -u
cd "$(dirname "$0")/.."
PY=${PY:-.venv/Scripts/python}
for rep in 1 2 3; do
  for model in opencode-go/deepseek-v4.1-flash opencode-go/glm-5.3-flash; do
    for mode in none hook; do
      "$PY" evals/trigger_eval.py --model "$model" --mode "$mode" --scope target \
        --repeats "$rep" --jobs "${JOBS:-4}" --out comparison | tail -n 3
    done
  done
done
