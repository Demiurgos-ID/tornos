#!/usr/bin/env python3
"""Fork patch 0006 generator: Tornos branding inside the desktop app.

Run from the upstream checkout root after 0001-0005. Anchors must match exactly once.

1. UI text: "OpenCode" -> "Tornos" where it names *this app*, in every locale (official/ and rune/).
   Kept as OpenCode where it names the server software (still OpenCode on the server), OpenCode
   Desktop (the Electron app it imports from), or OpenCode the company and its services
   (Go, Console, Free, sign-in, trademark): see KEEP.
2. The new-session wordmark: "tornos" in OpenCode's pixel style (same 6-unit grid, the same o/n
   letterforms, centred in the same 234x42 box), the splash outline to match, and the Easter-egg
   lodger moved from the final "e" into the upper hole of the final "s".
3. Project avatars: the letter comes from the project's own name, not its area
   ("Work › website" shows W for website, not for Work).
"""
import json
import pathlib
import re
import sys

D = "packages/desktop/"
LOC = D + "crates/opencode-i18n/locales/"

KEEP = (
    # OpenCode the company / services / accounts
    "provider.", "model.presets.", "session.go", "dialog.usageExceeded", "command.usage", "command.provider",
    "settings.extensions.console", "settings.about.trademark", "dialog.model.unpaid", "plugin.browser.settings.links.opencode",
    # The OpenCode server and its CLI
    "server.", "session.error.incompatible", "plugin.terminal.", "plugin.details.setup.", "project.settings.extensions.empty.",
    "dialog.mcp.signIn", "plugin.details.mcp.signIn", "plugin.browser.site.local", "dialog.provider.description",
    "error.chain.mcpFailed", "rune.composer.needServer", "rune.home.noServer", "rune.send.disconnected", "rune.sendFailed.reason.",
    "rune.stop.unreachable", "rune.plugins.trust.capabilities.serverWrite", "rune.sidecar.", "rune.renderer.", "rune.web.needsWasm",
    # Updates come from the fork, not OpenCode; upstream's updater text stays as it is (updates are off)
    "plugin.updater.",
    # OpenCode Desktop (the Electron app) and the official mobile app it advertises
    "rune.storage.seed", "rune.plugins.refused.remoteUnsupported", "rune.tips.mobile",
    # Bug reports for upstream code still go to the OpenCode team
    "error.page.report",
)
LINE = re.compile(r'^(\s*)"([^"]+)"(\s*:\s*)"(.*)"(,?)\s*$')


def rebrand_locales():
    changed = files = 0
    for f in sorted(pathlib.Path(LOC).glob("*/*.json")):
        if f.parent.name not in ("official", "rune"):
            continue
        out, n = [], 0
        for line in f.read_text(encoding="utf-8").split("\n"):
            m = LINE.match(line)
            if m and "OpenCode" in m.group(4) and not m.group(2).startswith(KEEP):
                line = line.replace("OpenCode", "Tornos")
                n += 1
            out.append(line)
        if n:
            text = "\n".join(out)
            json.loads(text)  # still valid JSON
            f.write_text(text, encoding="utf-8")
            changed += n
            files += 1
    en = pathlib.Path(LOC + "official/en.json")
    s = en.read_text(encoding="utf-8")
    old = '"settings.about.description": "Tornos, the open source coding agent"'
    if s.count(old) != 1:
        sys.exit("en.json: about description anchor not found")
    en.write_text(s.replace(old, '"settings.about.description": "Tornos, a fork of OpenCode, the open source coding agent"'), encoding="utf-8")
    print(f"ok locales: {changed} strings in {files} files")


# ---- "tornos" on OpenCode's 6-unit pixel grid: 4 columns x 7 rows per letter (row 0 = ascender,
# rows 1-5 = x-height, row 6 = descender), letters 30 units apart, centred in the 234 x 42 box.
LETTERS = {
    "t": ({(1, r) for r in range(6)} | {(0, 1), (2, 1), (3, 1), (2, 5), (3, 5)}, set()),
    "o": ({(c, 1) for c in range(4)} | {(0, r) for r in range(2, 6)} | {(3, r) for r in range(2, 6)} | {(1, 5), (2, 5)},
          {(c, r) for c in (1, 2) for r in (3, 4)}),
    "r": ({(0, 1), (1, 1), (2, 1)} | {(0, r) for r in range(2, 6)}, set()),
    "n": ({(0, 1), (1, 1), (2, 1)} | {(0, r) for r in range(2, 6)} | {(3, r) for r in range(2, 6)},
          {(c, r) for c in (1, 2) for r in (3, 4, 5)}),
    "s": ({(c, 1) for c in range(4)} | {(0, 2)} | {(c, 3) for c in range(4)} | {(3, 4)} | {(c, 5) for c in range(4)},
          {(0, 4), (1, 4), (2, 4)}),
}
WORD = "tornos"
X0 = (234 - (len(WORD) * 30 - 6)) // 2  # 30


def rects():
    out = []
    for i, ch in enumerate(WORD):
        stem, weak = LETTERS[ch]
        x0 = X0 + i * 30
        for cells, counter in ((stem, False), (weak, True)):
            for r in range(7):
                cols = sorted(c for c, rr in cells if rr == r)
                run = []
                for c in cols + [None]:
                    if run and (c is None or c != run[-1] + 1):
                        out.append((x0 + run[0] * 6, r * 6, len(run) * 6, 6, counter))
                        run = []
                    if c is not None:
                        run.append(c)
    return out


def outline(cells, x0):
    """SVG path tracing the boundary of a set of 6x6 cells (outer loops and holes)."""
    edges = {}
    for c, r in cells:
        x, y = x0 + c * 6, r * 6
        for (a, b), n in ((((x, y), (x + 6, y)), (c, r - 1)), (((x + 6, y), (x + 6, y + 6)), (c + 1, r)),
                          (((x + 6, y + 6), (x, y + 6)), (c, r + 1)), (((x, y + 6), (x, y)), (c - 1, r))):
            if n not in cells:
                edges.setdefault(a, []).append(b)
    parts = []
    while edges:
        start = next(iter(edges))
        loop, p = [start], start
        while True:
            q = edges[p].pop()
            if not edges[p]:
                del edges[p]
            if q == start:
                break
            loop.append(q)
            p = q
        pts = [pt for i, pt in enumerate(loop)
               if not ((loop[i - 1][0] == pt[0] == loop[(i + 1) % len(loop)][0]) or (loop[i - 1][1] == pt[1] == loop[(i + 1) % len(loop)][1]))]
        parts.append("M" + "".join(("" if i == 0 else ("H" if b[1] == a[1] else "V")) + (f"{b[0]} {b[1]}" if i == 0 else str(b[0] if b[1] == a[1] else b[1]))
                                    for i, (a, b) in enumerate(zip([pts[-1]] + pts[:-1], pts))) + "Z")
    return "".join(parts)


def replace_block(path, start_pat, new_block):
    s = open(path).read()
    m = re.search(start_pat + r".*?\n\s*\];", s, re.S)
    if not m or len(re.findall(start_pat, s)) != 1:
        sys.exit(f"{path}: block {start_pat!r} not found exactly once")
    open(path, "w").write(s[:m.start()] + new_block + s[m.end():])
    print("ok", path)


def edit(path, old, new, count=1):
    s = open(path).read()
    if s.count(old) != count:
        sys.exit(f"{path}: expected {count} match(es) for:\n{old[:200]}")
    open(path, "w").write(s.replace(old, new))
    print("ok", path)


def wordmark():
    rs = rects()
    def tup(t, f):
        x, y, w, h, c = t
        return f"({x}{f}, {y}{f}, {w}{f}, {h}{f}, {'true' if c else 'false'})"
    body = lambda f: "\n".join("        " + ", ".join(tup(t, f) for t in rs[i:i + 5]) + "," for i in range(0, len(rs), 5))
    replace_block(D + "features/egg/src/view.rs", r"    const RECTS: \[\(f32, f32, f32, f32, bool\); \d+\] = \[",
                  f"    // Fork (Tornos): \"tornos\" on OpenCode's pixel grid.\n    const RECTS: [(f32, f32, f32, f32, bool); {len(rs)}] = [\n{body('.')}\n    ];")
    replace_block(D + "features/egg/src/draw.rs", r"const RECTS: \[\(f64, f64, f64, f64, bool\); \d+\] = \[",
                  f"// Fork (Tornos): \"tornos\" on OpenCode's pixel grid.\nconst RECTS: [(f64, f64, f64, f64, bool); {len(rs)}] = [\n{body('.').replace('        ', '    ')}\n];")
    paths = [outline(LETTERS[ch][0], X0 + i * 30) for i, ch in enumerate(WORD)]
    sp = D + "apps/desktop/src/shell/view/splash.rs"
    replace_block(sp, r"const WORDMARK_PATHS: \[&str; 8\] = \[",
                  "// Fork (Tornos): \"tornos\" outlines, traced from the same pixel grid as the wordmark.\n"
                  f"const WORDMARK_PATHS: [&str; {len(paths)}] = [\n" + "\n".join(f'    "{p}",' for p in paths) + "\n];")
    edit(sp, "fn wordmark_paths() -> &'static [Path; 8] {\n    static PARSED: OnceLock<[Path; 8]> = OnceLock::new();",
         f"fn wordmark_paths() -> &'static [Path; {len(paths)}] {{\n    static PARSED: OnceLock<[Path; {len(paths)}]> = OnceLock::new();")
    # The lodger's hole: the final "s"'s upper counter (cells c1-c3 of row 2): centre x = X0+150+6+9.
    hx = X0 + 5 * 30 + 6 + 9
    edit(D + "features/egg/src/lodger/mod.rs", "pub const HOLE: [f64; 2] = [222.0, 15.0];",
         f"// Fork (Tornos): the upper hole of the final \"s\".\npub const HOLE: [f64; 2] = [{hx}.0, 15.0];")


def avatar():
    edit(D + "crates/project-icon/src/lib.rs",
         """impl<'a> From<&'a opencode_kit::model::Project> for Project<'a> {
    fn from(p: &'a opencode_kit::model::Project) -> Project<'a> {
        Project { id: &p.id, name: &p.name, directory: &p.directory, image: p.icon.source(&p.id), color: &p.icon.color }
    }
}""",
         """impl<'a> From<&'a opencode_kit::model::Project> for Project<'a> {
    fn from(p: &'a opencode_kit::model::Project) -> Project<'a> {
        Project { id: &p.id, name: own_name(&p.name), directory: &p.directory, image: p.icon.source(&p.id), color: &p.icon.color }
    }
}

/// Fork (Tornos): a project named `Area › Name` (or `Area / Name`) is marked by its own name.
fn own_name(name: &str) -> &str {
    for sep in [" \\u{203a} ", " / "] {
        if let Some((area, own)) = name.split_once(sep)
            && !area.trim().is_empty()
            && !own.trim().is_empty()
        {
            return own.trim();
        }
    }
    name
}""")


if __name__ == "__main__":
    rebrand_locales()
    wordmark()
    avatar()
