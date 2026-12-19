// Tornos search: lets the phone search inside conversations, not just titles.
// A server plugin for OpenCode v2. It adds one RPC, `tornos-search/search`, reachable at
// POST /api/rpc/tornos-search/search {"input":{"query":"...","limit":40}}.
// It reads this server's own chat database read-only and returns, per matching chat, its id,
// title, last update and a short snippet around the first hit. Nothing else leaves the box.
import os from "node:os"
import path from "node:path"

const MAX_TEXT = 64 * 1024
const SNIPPET = 70

function databasePath(options) {
  if (options && typeof options.database === "string") return options.database
  const data = process.env.XDG_DATA_HOME || path.join(os.homedir(), ".local", "share")
  return path.join(data, "opencode", "opencode.db")
}

async function open(file) {
  try {
    const { Database } = await import("bun:sqlite")
    const db = new Database(file, { readonly: true })
    return { all: (sql, params) => db.query(sql).all(...params), close: () => db.close() }
  } catch (bunError) {
    const { DatabaseSync } = await import("node:sqlite")
    const db = new DatabaseSync(file, { readOnly: true })
    return { all: (sql, params) => db.prepare(sql).all(...params), close: () => db.close() }
  }
}

function terms(query) {
  return String(query ?? "")
    .toLowerCase()
    .split(/\s+/)
    .map((t) => t.trim())
    .filter((t) => t.length > 0)
    .slice(0, 6)
}

function snippet(text, words) {
  const flat = String(text ?? "").replace(/\s+/g, " ").trim()
  const lower = flat.toLowerCase()
  let at = -1
  for (const w of words) {
    const i = lower.indexOf(w)
    if (i >= 0 && (at < 0 || i < at)) at = i
  }
  if (at < 0) return flat.slice(0, SNIPPET * 2)
  const start = Math.max(0, at - SNIPPET)
  const end = Math.min(flat.length, at + SNIPPET)
  return (start > 0 ? "…" : "") + flat.slice(start, end) + (end < flat.length ? "…" : "")
}

// Text of user prompts, finished assistant replies (text parts) and compaction summaries.
const SQL = (words) => `
WITH t AS (
  SELECT m.session_id AS sid, m.id AS mid, substr(json_extract(m.data, '$.text'), 1, ${MAX_TEXT}) AS text
  FROM session_message m WHERE m.type = 'user' AND json_valid(m.data)
  UNION ALL
  SELECT m.session_id, m.id, substr(json_extract(m.data, '$.summary'), 1, ${MAX_TEXT})
  FROM session_message m WHERE m.type = 'compaction' AND json_valid(m.data)
  UNION ALL
  SELECT p.session_id, p.message_id, substr(json_extract(p.data, '$.text'), 1, ${MAX_TEXT})
  FROM session_part p WHERE p.type = 'text' AND json_valid(p.data)
)
SELECT s.id AS id, s.title AS title, s.project_id AS project, s.directory AS directory, s.time_updated AS updated, t.text AS text
FROM t JOIN session_v2 s ON s.id = t.sid
WHERE s.parent_id IS NULL AND s.time_archived IS NULL AND t.text IS NOT NULL
  AND ${words.map(() => "instr(lower(t.text), ?) > 0").join(" AND ")}
ORDER BY s.time_updated DESC, t.mid DESC
LIMIT 2000`

const TITLES = (words) => `
SELECT s.id AS id, s.title AS title, s.project_id AS project, s.directory AS directory, s.time_updated AS updated
FROM session_v2 s
WHERE s.parent_id IS NULL AND s.time_archived IS NULL
  AND ${words.map(() => "instr(lower(coalesce(s.title, '')), ?) > 0").join(" AND ")}
ORDER BY s.time_updated DESC LIMIT 200`

function entry(r) {
  return { id: r.id, title: r.title ?? "", projectID: r.project ?? "", directory: r.directory ?? "", updated: Number(r.updated) || 0 }
}

const Input = {
  type: "object",
  properties: { query: { type: "string" }, limit: { type: "number" } },
  required: ["query"],
}
const Output = {
  type: "object",
  properties: {
    version: { type: "number" },
    results: {
      type: "array",
      items: {
        type: "object",
        properties: {
          id: { type: "string" },
          title: { type: "string" },
          projectID: { type: "string" },
          directory: { type: "string" },
          updated: { type: "number" },
          snippet: { type: "string" },
          titleMatch: { type: "boolean" },
        },
      },
    },
  },
}

export default {
  id: "tornos-search",
  async setup(ctx) {
    const file = databasePath(ctx.options)
    await ctx.rpc.register(
      { id: "tornos-search", methods: { search: { input: Input, output: Output } }, events: {} },
      {
        search: async (input) => {
          const words = terms(input?.query)
          const limit = Math.max(1, Math.min(100, Number(input?.limit) || 40))
          if (words.length === 0) return { version: 1, results: [] }
          const db = await open(file)
          try {
            const found = new Map()
            for (const r of db.all(TITLES(words), words)) {
              found.set(r.id, { ...entry(r), snippet: "", titleMatch: true })
            }
            for (const r of db.all(SQL(words), words)) {
              const hit = found.get(r.id)
              if (hit && hit.snippet) continue
              if (hit) hit.snippet = snippet(r.text, words)
              else found.set(r.id, { ...entry(r), snippet: snippet(r.text, words), titleMatch: false })
            }
            const results = [...found.values()].sort((a, b) => b.updated - a.updated).slice(0, limit)
            return { version: 1, results }
          } finally {
            db.close()
          }
        },
      },
    )
  },
}
