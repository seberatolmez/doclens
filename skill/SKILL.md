---
name: doclens
description: Read office documents and PDFs as agent-readable Markdown. Use whenever a .docx, .xlsx, .xls, .pptx, .pdf, or .epub file needs to be read, summarized, or questioned — a spec document, requirements, report, spreadsheet, slide deck, paper, or contract. Converts to Markdown, extracts embedded images for on-demand viewing, caches by content hash.
---

## When to use

Any `.docx`, `.xlsx`, `.xls`, `.pptx`, `.pdf`, or `.epub` file. Do NOT use it for plain text, Markdown, CSV, or code files — read those directly.

## Convert

Run the script (path relative to this skill's directory; give it the document's absolute path):

```bash
python scripts/doclens.py "<path-to-document>"
```

It prints a one-line summary, the Markdown inline when short (≤20k chars), otherwise the path of the saved `.md` under `.doclens/<hash>/`. Repeat conversions of the same file are free (cache).

- Requires: `pip install "markitdown[docx,xlsx,pptx,pdf]"`
- Exit 1 with that install hint means the package is missing; exit 2 means not a real file.

## Read the result

- Read the printed Markdown or the saved `.md` file.
- Embedded images were extracted to `assets/` next to the `.md`. Open one with your image-read tool **only when the question needs a figure** (chart values, diagram, screenshot); each placeholder states its slide/page position and size.
- Heed warnings: "looks scanned" → almost no extractable text; open the PDF natively (vision models) or use OCR. "large document" → read the `.md` in ranges.
- Vision models: a short text PDF can be read natively instead; still use this skill for office formats.
