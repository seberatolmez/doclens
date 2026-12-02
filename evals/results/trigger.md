# Trigger eval (M3) - opencode-go/deepseek-v4.1-flash - skill only, no hook

Runs: 15 | converted: 12/15 (80%) | correct: 15/15 | runs that loaded the skill: 12/15
Decision rule (plan 6.4): conversion rate < 90% -> build the OpenCode nudge hook in M4.

| question | converted | correct | tool calls | tools used | s |
|---|---|---|---|---|---|
| spec.docx#0 | True | True | 3 | glob,skill,shell | 28 |
| spec.docx#1 | True | True | 7 | shell,skill,shell,shell,shell,shell,shel | 20 |
| spec.docx#2 | True | True | 2 | skill,shell | 17 |
| spec.docx#3 | True | True | 6 | skill,shell,shell,shell,shell,read | 40 |
| requirements.docx#0 | True | True | 3 | shell,skill,shell | 20 |
| requirements.docx#1 | True | True | 4 | glob,skill,execute,shell | 24 |
| requirements.docx#2 | True | True | 4 | skill,shell,shell,shell | 24 |
| sales.xlsx#0 | True | True | 3 | read,skill,shell | 21 |
| sales.xlsx#1 | True | True | 3 | shell,skill,shell | 25 |
| sales.xlsx#2 | False | True | 2 | shell,shell | 15 |
| inventory.xlsx#0 | False | True | 2 | shell,shell | 15 |
| inventory.xlsx#1 | True | True | 2 | skill,shell | 19 |
| deck.pptx#0 | True | True | 3 | read,skill,shell | 22 |
| deck.pptx#1 | False | True | 5 | shell,shell,shell,shell,shell | 23 |
| deck.pptx#2 | True | True | 5 | shell,skill,shell,shell,read | 25 |

Tool names seen: execute, glob, read, shell, skill
Total tokens: 688,199 | total cost: $0.0000
