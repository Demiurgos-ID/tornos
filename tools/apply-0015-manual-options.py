#!/usr/bin/env python3
"""Fork patch 0015 generator: in Sort > Manual, the List options (sliders) button is always at the top.

Upstream puts the button on the first section's header anywhere in the list. When that section is
below the open tabs (or scrolled out of view), the button can't be found, and there is no other way
back to Sort > Recent. Now it's on the first entry's header only when the list starts with a
section; otherwise a plain "Sessions" header with the button heads the list.
Run from the upstream checkout root after 0001-0014. Anchors must match exactly once.
"""
import sys

P = "packages/desktop/apps/desktop/src/shell/view/sidebar/sections/mod.rs"
s = open(P).read()
old = "    let options_at = laid.entries.iter().position(|e| matches!(e, Entry::Section(..)));"
new = """    // Fork (Tornos): only on a section that heads the list; otherwise on the Sessions header at the
    // top (a section further down can be out of sight, and then there's no way back to Recent).
    let options_at = matches!(laid.entries.first(), Some(Entry::Section(..))).then_some(0);"""
if s.count(old) != 1:
    sys.exit(f"{P}: anchor not found exactly once")
open(P, "w").write(s.replace(old, new))
print("ok", P)
