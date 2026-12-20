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

// The area of a project name, by the desktop's rule (`model::split_area`): what comes before the
// first " › " or, failing that, " / " (spaces around it), when both sides have text
// ("Month-end › December close" and "Month-end / December close" are "Month-end"); else undefined.
export function areaOf(projectName) {
  const name = String(projectName ?? "")
  for (const sep of [" \u203a ", " / "]) {
    const at = name.indexOf(sep)
    if (at < 0) continue
    const area = name.slice(0, at).trim()
    const project = name.slice(at + sep.length).trim()
    if (area && project) return area
  }
  return undefined
}
