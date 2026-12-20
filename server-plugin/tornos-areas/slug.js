// Tornos areas: the folder name of an area. Every client (desktop, phone) uses the same rule,
// so each finds the same folder: lowercase; spaces and `›` become `-`; anything outside
// [a-z0-9-] is dropped; repeated dashes collapse; leading and trailing dashes go; empty becomes "area".
export function areaSlug(name) {
  const slug = String(name ?? "")
    .toLowerCase()
    .replace(/[ \u203a]/g, "-")
    .replace(/[^a-z0-9-]/g, "")
    .replace(/-+/g, "-")
    .replace(/^-+|-+$/g, "")
  return slug || "area"
}

// The area of a project name: what comes before the first `›` ("Month-end › December close" is
// "Month-end"), or undefined when the name has no area.
export function areaOf(projectName) {
  const name = String(projectName ?? "")
  const at = name.indexOf("\u203a")
  if (at < 0) return undefined
  const area = name.slice(0, at).trim()
  return area || undefined
}
