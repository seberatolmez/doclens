// doclens OpenCode plugin: converts office documents before the agent improvises with unzip.
// Layout: .opencode/plugins/doclens.js next to .opencode/skills/doclens/ (whose script it runs).
// Fail open: every failure leaves the prompt or read unchanged, so the skill stays the fallback.
// Hooks never reject: a failed preparation would stop the prompt from being admitted at all.
import { execFile } from "node:child_process"
import { readdir, stat } from "node:fs/promises"
import { fileURLToPath } from "node:url"
import path from "node:path"

const SCRIPT = fileURLToPath(new URL("../skills/doclens/scripts/doclens.py", import.meta.url))
// SKILL.md's extensions minus .pdf: OpenCode already hands PDFs to the model natively.
const OFFICE = new Set([".docx", ".xlsx", ".xls", ".pptx", ".epub"])
const MAX_FILES = 10 // shortcut: cap per prompt so a document-heavy folder cannot stall admission; make it a time budget if users hit it
const TIMEOUT_MS = 30_000

// doclens.py prints "name -> <abs .md path> (~N tokens, M images[, cached])"; parse line 1.
// Same repo as this plugin, so the format is pinned by tests/check_doclens.py.
function convert(dir, src) {
  return new Promise((resolve) => {
    execFile("python", [SCRIPT, src, "--out", path.join(dir, ".doclens")], {
      cwd: dir, timeout: TIMEOUT_MS, maxBuffer: 4 * 1024 * 1024, windowsHide: true,
      env: { ...process.env, PYTHONIOENCODING: "utf-8", PYTHONDONTWRITEBYTECODE: "1" },
    }, (error, stdout) => {
      const md = !error && String(stdout || "").match(/ -> (.+) \(/)?.[1] // greedy: a project path like "docs (v2)" contains " (" too
      resolve(md || null)
    })
  })
}

// doclens.py owns the real cache; this only skips its Python startup on repeat prompts.
const done = new Map()
async function converted(dir, src) {
  try {
    const s = await stat(src)
    const key = `${dir}|${src}|${s.mtimeMs}|${s.size}`
    if (!done.has(key)) {
      const md = await convert(dir, src)
      if (md) done.set(key, md) // failures stay unmemoized: markitdown may be installed between prompts
    }
    return done.get(key)
  } catch { return null }
}

// The session's own folder: 2.x keeps it under location (as in beyin-v3-bridge.js).
function directoryOf(value) {
  const directory = value?.location?.directory ?? value?.directory
  return typeof directory === "string" && directory ? directory : undefined
}

async function dirFor(ctx, sessionID) {
  try { return directoryOf(await ctx.session.get({ sessionID })) ?? directoryOf(ctx) } catch { return directoryOf(ctx) }
}

// Prompt-time nudge: convert the folder's office docs and point at the Markdown.
async function nudge(ctx, event) {
  try {
    const dir = await dirFor(ctx, event.sessionID)
    if (!dir) return
    const names = (await readdir(dir, { withFileTypes: true }))
      .filter((e) => e.isFile() && OFFICE.has(path.extname(e.name).toLowerCase()))
      .slice(0, MAX_FILES).map((e) => path.join(dir, e.name))
    for (const f of event.prompt.files ?? []) {
      if (String(f?.uri ?? "").startsWith("file://")) {
        const p = fileURLToPath(f.uri)
        if (OFFICE.has(path.extname(p).toLowerCase()) && !names.includes(p)) names.push(p)
      }
    }
    if (!names.length) return
    const mds = await Promise.all(names.map((n) => converted(dir, n)))
    const lines = names.map((n, i) => mds[i] && `- ${path.basename(n)} -> ${mds[i]}`).filter(Boolean)
    if (!lines.length) return
    event.prompt.text = (event.prompt.text ?? "") +
      "\n\n[doclens] These office documents are already converted to Markdown; read the .md files instead of the originals (images live in the assets folder next to each .md, open one only when a question needs it):\n" +
      lines.join("\n")
  } catch {}
}

// Safety net for docs the nudge missed (subfolders, later prompts): read on an office
// file serves its Markdown instead of failing into an unzip improvisation.
async function redirect(ctx, event) {
  try {
    if (event.tool !== "read") return
    const raw = event.input?.path
    if (typeof raw !== "string" || !OFFICE.has(path.extname(raw).toLowerCase())) return
    const dir = await dirFor(ctx, event.sessionID)
    if (!dir) return
    const md = await converted(dir, path.isAbsolute(raw) ? raw : path.join(dir, raw))
    if (md) event.input.path = md
  } catch {}
}

export default {
  id: "doclens",
  async setup(ctx) {
    await ctx.session.hook("prompt", (event) => nudge(ctx, event))
    await ctx.tool.hook("execute.before", (event) => redirect(ctx, event))
  },
}
