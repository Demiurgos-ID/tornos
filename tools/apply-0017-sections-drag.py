#!/usr/bin/env python3
"""Fork patch 0017 generator: drag chats into and out of sections; New session in a section.

Dragging a chat (Recent sidebar):
- onto a section (its header or any chat in it): the chat goes into that section. A section placed
  automatically by its chats' project gets pinned there first, so adding a chat from another
  project doesn't make it jump to the top;
- onto its own project's chats or header: it comes out of its section;
- onto another project: it moves there (0014), leaving its section.
Right-click a section's header > New session: a new chat in the section's project, in the section.
Run from the upstream checkout root after 0001-0016. Anchors must match exactly once.
"""
import re
import subprocess
import sys

D = "packages/desktop/"
NAV = D + "apps/desktop/src/shell/navigation/"


def edit(path, old, new):
    s = open(path).read()
    if s.count(old) != 1:
        sys.exit(f"{path}: anchor found {s.count(old)} times, expected 1:\n{old[:200]}")
    open(path, "w").write(s.replace(old, new))
    print("ok", path)


# ---- 2. The section a chat or new chat belongs with (move_chat.rs).
edit(NAV + "move_chat.rs", """/// A new chat in project `project`'s folder on `server`""", """/// Section `id`'s project: its Move to home, or the one project all its chats share.
pub fn section_project(s: &App, id: &str) -> Option<(ServerKey, String)> {
    let doc = &crate::tabs::sections::state(s).doc;
    let sec = doc.get(id)?;
    if let Some(h) = sec.home.as_deref() {
        let (srv, pid) = h.split_once('\\0')?;
        return Some((ServerKey(std::sync::Arc::from(srv)), pid.to_owned()));
    }
    let (input, _) = super::cached_view(s);
    let mut keys = sec
        .members
        .iter()
        .filter_map(|m| input.sessions.iter().find(|x| &*x.uid == m.as_str()))
        .map(|x| (x.server.clone(), x.project_id.as_deref().map(str::to_owned)));
    let first = keys.next()?;
    let pid = first.1.clone()?;
    keys.all(|k| k == first).then(|| (first.0.clone(), pid))
}

/// Chat `uid`'s server and project.
pub fn chat_project(s: &App, uid: &str) -> Option<(ServerKey, String)> {
    let (input, _) = super::cached_view(s);
    input.sessions.iter().find(|x| &*x.uid == uid).and_then(|x| Some((x.server.clone(), x.project_id.as_deref()?.to_owned())))
}

/// A new chat in project `project`'s folder on `server`""")

# ---- 3. chat_drag.rs: sections as drop targets.
C = NAV + "chat_drag.rs"
s = open(C).read()
a = s.index("/// The header (section id, drop target) nearest above `y`")
b = s.index("/// Swallows the press that ends a drag")
s = s[:a] + '''/// The list section under `y`: its header or one of its chats there, else the nearest header above.
fn section_at(s: &App, y: f32, dragged: &str) -> Option<String> {
    let (_, list) = super::cached_view(s);
    let live = s.kernel.slots.untracked(&CHAT_LIVE);
    let (rows, heads) = (live.rows.borrow(), live.heads.borrow());
    let inside = |r: &[f32; 4]| y >= r[1] && y <= r[1] + r[3];
    for sec in &list.sections {
        if heads.get(&sec.id).is_some_and(|(r, _)| inside(r))
            || sec.rows.iter().any(|row| row.uid() != dragged && rows.get(row.uid()).is_some_and(|r| inside(r)))
        {
            return Some(sec.id.clone());
        }
    }
    list.sections
        .iter()
        .filter_map(|sec| heads.get(&sec.id).map(|(r, _)| (sec.id.clone(), r[1])))
        .filter(|(_, top)| *top <= y)
        .max_by(|a, b| a.1.total_cmp(&b.1))
        .map(|(id, _)| id)
}

/// Whether dropping chat `uid` (of project section `own`) on list section `sec` does something:
/// another section, another project, or its own project while it's in a section.
fn valid(s: &App, uid: &str, own: &str, sec: &str) -> bool {
    let doc = &crate::tabs::sections::state(s).doc;
    if let Some(doc_id) = sec.strip_prefix("section:") {
        return doc.get(doc_id).is_some() && doc.section_of(uid).is_none_or(|x| x.id != doc_id);
    }
    let is_project = s.kernel.slots.untracked(&CHAT_LIVE).heads.borrow().get(sec).is_some_and(|(_, h)| h.is_some());
    is_project && (sec != own || doc.section_of(uid).is_some())
}

/// Chat `uid` into section `id`, pinning an automatically placed section to its project first.
fn add_to_section(s: &mut App, uid: &str, id: &str) {
    let Some(sec) = crate::tabs::sections::state(s).doc.get(id).cloned() else { return };
    if sec.home.is_none()
        && let Some(home) = super::move_chat::section_project(s, id)
        && super::move_chat::chat_project(s, uid) != Some(home.clone())
    {
        crate::tabs::sections::sessions::set_home(s, id, Some(format!("{}\\0{}", home.0.as_str(), home.1)));
    }
    crate::tabs::sections::sessions::add(s, uid, id);
    crate::status_toast::succeed(s, format!("Added to {}", sec.name), "");
}

/// A section header in Recent, as a drop target: where it is, lit while a chat would go in.
pub(crate) fn user_head(s: &App, p: &opencode_ui::palette::Pal, list_id: &str, inner: rune::El) -> rune::El {
    let id = list_id.to_owned();
    rune::el()
        .key(format!("nav-drop-{list_id}"))
        .w_full()
        .radius(6.0)
        .fill(if hot(s, list_id) { p.pressed } else { rune::Color::TRANSPARENT })
        .child(inner)
        .on_layout_tx(move |s: &mut App, rect: [f32; 4], tx: &mut Tx| {
            tx.live_only();
            note_head(s, &id, rect, None);
        })
}

''' + s[b:]

old_move = """            let target = header_at(s, mid + d.dy).and_then(|(sec, head)| head.map(|_| sec)).filter(|sec| sec != own);"""
new_move = """            let target = section_at(s, mid + d.dy, uid).filter(|sec| valid(s, uid, own, sec));"""
assert s.count(old_move) == 1, "move anchor"
s = s.replace(old_move, new_move)

old_up = """                    let head = target.and_then(|t| s.kernel.slots.untracked(&CHAT_LIVE).heads.borrow().get(&t).and_then(|(_, h)| h.clone()));
                    if let Some((to, project, name)) = head {
                        let to = ServerKey(std::sync::Arc::from(to.as_str()));
                        super::move_chat::start(s, server, id, &to, &project, &name);
                    }"""
new_up = """                    let Some(t) = target else { return };
                    if let Some(doc_id) = t.strip_prefix("section:") {
                        add_to_section(s, uid, doc_id);
                        return;
                    }
                    let head = s.kernel.slots.untracked(&CHAT_LIVE).heads.borrow().get(&t).and_then(|(_, h)| h.clone());
                    let in_section = crate::tabs::sections::state(s).doc.section_of(uid).is_some();
                    if in_section {
                        crate::tabs::sections::sessions::remove(s, uid);
                    }
                    if t != own {
                        if let Some((to, project, name)) = head {
                            let to = ServerKey(std::sync::Arc::from(to.as_str()));
                            super::move_chat::start(s, server, id, &to, &project, &name);
                        }
                    } else if in_section {
                        crate::status_toast::succeed(s, "Taken out of its section", "");
                    }"""
assert s.count(old_up) == 1, "up anchor"
s = s.replace(old_up, new_up)
s = s.replace("//! Fork (Tornos): drag a chat in the Recent sidebar onto a project to move it there\n//! (`move_chat`).",
              "//! Fork (Tornos): drag a chat in the Recent sidebar onto a project to move it there\n//! (`move_chat`), onto a section to put it in, or onto its own project to take it out of its section.")
open(C, "w").write(s)
print("ok", C)

# ---- 4. Section headers in Recent are drop targets.
edit(NAV + "list.rs", """                            Some(SectionHeading::User { id, name }) => user_header(s, p, section, id, name),""",
     """                            Some(SectionHeading::User { id, name }) => super::chat_drag::user_head(s, p, &section.id, user_header(s, p, section, id, name)),""")

# ---- 5. Right-click a section's header > New session (in its project, in the section).
M = D + "apps/desktop/src/shell/view/sidebar/sections/menu.rs"
edit(M, """    let menu = Menu::new(section.name.clone())
        .min_width(192.0)
        .item(Item::new("rename", t!("rune.sections.rename")))
        .item(Item::new("toggle", if collapsed {""", """    let menu = Menu::new(section.name.clone())
        .min_width(192.0)
        .item(Item::new("new-session", t!("command.session.new")))
        .separator()
        .item(Item::new("rename", t!("rune.sections.rename")))
        .item(Item::new("toggle", if collapsed {""")
edit(M, """            Some("home:auto") => sec::sessions::set_home(s, &id, None),""", """            Some("new-session") => {
                // Fork (Tornos): a new chat in the section's project, put in the section.
                match crate::shell::navigation::move_chat::section_project(s, &id) {
                    Some((srv, project)) => crate::shell::navigation::move_chat::new_session(s, &srv, &project, tx),
                    None => s.new_session(tx),
                }
                if let Some(uid) = s.current_tab() {
                    sec::sessions::add(s, &uid, &id);
                }
            }
            Some("home:auto") => sec::sessions::set_home(s, &id, None),""")

# ---- Guard: the drag slots stay registered.
reg = subprocess.run(["grep", "-rh", "register_slot", D + "apps/desktop/src"], capture_output=True, text=True).stdout
for name in re.findall(r"static (\w+): Slot<", open(C).read()):
    if f"chat_drag::{name})" not in reg:
        sys.exit(f"slot {name} is declared but never registered")
print("ok slots registered")
