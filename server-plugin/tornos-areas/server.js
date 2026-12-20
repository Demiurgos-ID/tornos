// Tornos areas: shared context for every chat in an Area.
//
// An Area is the part of a project's name before `›` ("Month-end › December close" is in
// "Month-end"). Each area can carry instructions and facts, kept as files on this server's box,
// outside every git repo:
//
//   <data>/opencode/tornos/areas/<area-slug>/instructions.md   how to work in the area
//                                            facts.md          names, conventions, corrections
//                                            settings.json     { area, loadInstructions, loadFacts, updated, updatedBy, memory }
//                                            history/<time>-<file>.md   the file's previous text, each time it is overwritten
//
// <data> is $XDG_DATA_HOME, else ~/.local/share (the folder the chat database sits in), or the
// plugin option `dir` for the areas folder itself.
//
// How it loads into chats (server side, so it works from the phone and any client): a server
// plugin hook. OpenCode runs the session `context` hook (and `compaction` and `generate`, the
// other requests that build a prompt) before it sends each request; the hook finds the chat's
// project (`ctx.session.get`), reads its name from the project table (read-only), takes the area
// before `›`, and, when that area has files with loading on, appends one system part holding
// them. Nothing is written into any project folder, and no OpenCode source changes.
//
// It also adds RPCs (the plugin pattern `tornos-search` uses: `POST /api/rpc/<id>/<method>`, the
// server's own auth, and a `?directory=<any project folder>` location), which the desktop's Area
// context page and the phone use to list, read and write the files (the phone has no file-write route):
//   POST /api/rpc/tornos-areas/list {"input":{}}
//        -> { version, areas: [{ area, slug, updated, updatedBy, hasInstructions, hasFacts }] }
//   POST /api/rpc/tornos-areas/get {"input":{"area":"Month-end"}}
//   POST /api/rpc/tornos-areas/put {"input":{"area":"Month-end","instructions":"...","facts":"...",
//                                            "loadInstructions":true,"loadFacts":true,"updatedBy":"desktop"}}
// Both answer { version, area, slug, found, instructions, facts, settings }; `put` sets only
// the fields it is given, and keeps the unknown fields of settings.json (room for `memory`).
import fs from "node:fs/promises"
import os from "node:os"
import path from "node:path"
import { areaOf, areaSlug } from "./slug.js"

const MAX_FILE = 256 * 1024
const NAME_TTL = 5000

function dataHome() {
  return process.env.XDG_DATA_HOME || path.join(os.homedir(), ".local", "share")
}

function areasDir(options) {
  if (options && typeof options.dir === "string" && options.dir) return options.dir
  return path.join(dataHome(), "opencode", "tornos", "areas")
}

function databasePath(options) {
  if (options && typeof options.database === "string") return options.database
  return path.join(dataHome(), "opencode", "opencode.db")
}

async function openDatabase(file) {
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

async function readText(file) {
  try {
    return (await fs.readFile(file, "utf8")).slice(0, MAX_FILE)
  } catch (error) {
    if (error && error.code === "ENOENT") return ""
    throw error
  }
}

async function readJson(file) {
  try {
    const value = JSON.parse(await fs.readFile(file, "utf8"))
    return value && typeof value === "object" && !Array.isArray(value) ? value : {}
  } catch {
    return {}
  }
}

function defaults(area) {
  return { area, loadInstructions: true, loadFacts: true, updated: 0, updatedBy: "", memory: { model: null, refresh: "off" } }
}

async function load(root, area) {
  const slug = areaSlug(area)
  const dir = path.join(root, slug)
  const [instructions, facts, saved] = await Promise.all([
    readText(path.join(dir, "instructions.md")),
    readText(path.join(dir, "facts.md")),
    readJson(path.join(dir, "settings.json")),
  ])
  const found = Object.keys(saved).length > 0 || instructions !== "" || facts !== ""
  const settings = { ...defaults(area), ...saved }
  return { version: 1, area, slug, found, instructions, facts, settings }
}

// Moves a file's previous text into history/ before it is replaced.
async function keepOld(dir, name, next) {
  const file = path.join(dir, `${name}.md`)
  const old = await readText(file)
  if (old === "" || old === next) return
  const stamp = new Date().toISOString().replace(/[-:]/g, "").replace(/\.\d+Z$/, "Z")
  await fs.mkdir(path.join(dir, "history"), { recursive: true })
  await fs.writeFile(path.join(dir, "history", `${stamp}-${name}.md`), old)
}

async function store(root, input) {
  const area = String(input?.area ?? "").trim()
  if (!area) throw new Error("area is required")
  const slug = areaSlug(area)
  const dir = path.join(root, slug)
  await fs.mkdir(dir, { recursive: true })
  for (const name of ["instructions", "facts"]) {
    if (typeof input[name] !== "string") continue
    const text = input[name].slice(0, MAX_FILE)
    await keepOld(dir, name, text)
    await fs.writeFile(path.join(dir, `${name}.md`), text)
  }
  const saved = await readJson(path.join(dir, "settings.json"))
  const settings = { ...defaults(area), ...saved, area }
  if (typeof input.loadInstructions === "boolean") settings.loadInstructions = input.loadInstructions
  if (typeof input.loadFacts === "boolean") settings.loadFacts = input.loadFacts
  settings.updated = Date.now()
  settings.updatedBy = typeof input.updatedBy === "string" ? input.updatedBy.slice(0, 80) : ""
  await fs.writeFile(path.join(dir, "settings.json"), JSON.stringify(settings, null, 2) + "\n")
  return load(root, area)
}

// What a chat in `area` is told, or undefined when there is nothing to load.
function systemText(loaded) {
  const { settings } = loaded
  const parts = []
  if (settings.loadInstructions !== false && loaded.instructions.trim()) {
    parts.push(`## Instructions\n\n${loaded.instructions.trim()}`)
  }
  if (settings.loadFacts !== false && loaded.facts.trim()) {
    parts.push(`## Facts\n\n${loaded.facts.trim()}`)
  }
  if (parts.length === 0) return undefined
  const head =
    `# Area context: ${loaded.area}\n\n` +
    `This chat belongs to the "${loaded.area}" area. The notes below are shared by every chat in the area; follow them as standing instructions.`
  return `${head}\n\n${parts.join("\n\n")}`
}

async function list(root) {
  let slugs = []
  try {
    slugs = (await fs.readdir(root, { withFileTypes: true })).filter((e) => e.isDirectory()).map((e) => e.name)
  } catch (error) {
    if (!error || error.code !== "ENOENT") throw error
  }
  const areas = []
  for (const slug of slugs) {
    const dir = path.join(root, slug)
    const settings = await readJson(path.join(dir, "settings.json"))
    const [instructions, facts] = await Promise.all([readText(path.join(dir, "instructions.md")), readText(path.join(dir, "facts.md"))])
    areas.push({
      area: typeof settings.area === "string" && settings.area ? settings.area : slug,
      slug,
      updated: Number(settings.updated) || 0,
      updatedBy: typeof settings.updatedBy === "string" ? settings.updatedBy : "",
      hasInstructions: instructions.trim() !== "",
      hasFacts: facts.trim() !== "",
    })
  }
  areas.sort((a, b) => b.updated - a.updated)
  return { version: 1, areas }
}

const Settings = { type: "object" }
const Result = {
  type: "object",
  properties: {
    version: { type: "number" },
    area: { type: "string" },
    slug: { type: "string" },
    found: { type: "boolean" },
    instructions: { type: "string" },
    facts: { type: "string" },
    settings: Settings,
  },
}

export default {
  id: "tornos-areas",
  async setup(ctx) {
    const root = areasDir(ctx.options)
    const file = databasePath(ctx.options)
    const names = new Map()

    // The area a project belongs to (its name before `›`), kept briefly so a busy chat doesn't open the database each step.
    async function areaOfProject(projectID) {
      const hit = names.get(projectID)
      if (hit && Date.now() - hit.at < NAME_TTL) return hit.area
      let area
      try {
        const db = await openDatabase(file)
        try {
          area = areaOf(db.all("SELECT name FROM project WHERE id = ?", [projectID])[0]?.name)
        } finally {
          db.close()
        }
      } catch {
        area = undefined
      }
      names.set(projectID, { area, at: Date.now() })
      return area
    }

    async function add(event) {
      try {
        const session = await ctx.session.get({ sessionID: event.sessionID })
        const area = await areaOfProject(session.projectID)
        if (!area) return
        const text = systemText(await load(root, area))
        if (text) event.system.push({ type: "text", text })
      } catch {
        // A chat never fails because its area's notes couldn't be read.
      }
    }

    await ctx.session.hook("context", add)
    await ctx.session.hook("compaction", add)
    await ctx.session.hook("generate", add)

    const Input = {
      type: "object",
      properties: {
        area: { type: "string" },
        instructions: { type: "string" },
        facts: { type: "string" },
        loadInstructions: { type: "boolean" },
        loadFacts: { type: "boolean" },
        updatedBy: { type: "string" },
      },
      required: ["area"],
    }
    await ctx.rpc.register(
      {
        id: "tornos-areas",
        methods: {
          get: { input: { type: "object", properties: { area: { type: "string" } }, required: ["area"] }, output: Result },
          put: { input: Input, output: Result },
          list: { input: { type: "object", properties: {} }, output: { type: "object", properties: { version: { type: "number" }, areas: { type: "array", items: { type: "object" } } } } },
        },
        events: {},
      },
      {
        get: async (input) => load(root, String(input?.area ?? "").trim()),
        put: async (input) => store(root, input),
        list: async () => list(root),
      },
    )
  },
}
