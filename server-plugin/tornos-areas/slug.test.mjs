import test from "node:test"
import assert from "node:assert/strict"
import { areaSlug, areaOf } from "./slug.js"

// The same vectors sit beside the desktop's Rust copy (`areas.rs::slug`).
export const VECTORS = [
  ["Month-end", "month-end"],
  ["Month end", "month-end"],
  ["  Acme  ›  Finance ", "acme-finance"],
  ["A  B", "a-b"],
  ["--A--", "a"],
  ["Año fiscal 2026", "ao-fiscal-2026"],
  ["R&D / Ops", "rd-ops"],
  ["›", "area"],
  ["", "area"],
  ["日本語", "area"],
  ["a---b", "a-b"],
]

test("areaSlug follows the shared rule", () => {
  for (const [input, want] of VECTORS) assert.equal(areaSlug(input), want, JSON.stringify(input))
})

test("areaOf takes what precedes the first ›", () => {
  assert.equal(areaOf("Month-end \u203a December close"), "Month-end")
  assert.equal(areaOf("A \u203a B \u203a C"), "A")
  assert.equal(areaOf("No area"), undefined)
  assert.equal(areaOf("\u203a x"), undefined)
})
