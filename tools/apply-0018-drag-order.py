#!/usr/bin/env python3
"""Fork patch 0018 generator: sections above a project's chats and reorderable by dragging; chats
in a manual position inside their project (or section) by dragging.

Recent sidebar:
- Group by Project: a project's own sections are drawn right under its header, then its other
  chats (a headerless continuation, `project-rows:<server>\\0<project id>`).
- Dragging a section's header onto a sibling section (same project, same server, or the top level)
  moves it there in `sidebar.sections`' order.
- Dragging a chat onto another chat of the same project (or of the section it's in or goes into)
  gives it that chat's place. The order is kept per list in `sidebar.chatOrder` (global store):
  `<server>\\0<project id>` for a project's loose chats, `section:<id>` for a section. Chats in a
  list's order come first, in that order; the rest follow newest-first.
- Right-click a chat > Reset position takes it out of the order. Moving a chat to another project
  does too.
Run from the upstream checkout root after 0001-0017. Anchors must match exactly once.
"""
import re
import subprocess
import sys

D = "packages/desktop/apps/desktop/src/shell/"
NAV = D + "navigation/"


def edit(path, old, new, count=1):
    s = open(path).read()
    if s.count(old) != count:
        sys.exit(f"{path}: anchor found {s.count(old)} times, expected {count}:\n{old[:200]}")
    open(path, "w").write(s.replace(old, new))
    print("ok", path)


# ---- 1. The saved order: state beside the sections, loaded with them.
S = D + "tabs/sections/mod.rs"
edit(S, """    pub group_order: Vec<String>,
    /// The tabs open when last looked""", """    pub group_order: Vec<String>,
    /// Fork (Tornos): chats dragged into a place of their own in Recent, by list
    /// (`navigation::chat_order`).
    pub chat_order: Rc<HashMap<String, Vec<String>>>,
    /// The tabs open when last looked""")
edit(S, """    st.group_order = group_order;
""", """    st.group_order = group_order;
    st.chat_order = Rc::new(crate::shell::navigation::chat_order::load());
""")

open(NAV + "chat_order.rs", "w").write(r'''//! Fork (Tornos): chats in a manual position in the Recent sidebar. Each list keeps the uids a
//! person placed, in order: a project's loose chats under `<server>\0<project id>`, a section's
//! under `section:<id>`. Chats in a list's order come first, in that order; the rest follow
//! newest-first (`view_model::project`). Saved in the global store (`sidebar.chatOrder`), read at
//! launch; held in `SectionsState::chat_order`, so a change redraws the list as a section change does.

use std::collections::HashMap;
use std::rc::Rc;

use serde_json::{Value, json};

use crate::App;

const KEY: &str = "sidebar.chatOrder";
const GLOBAL: &str = "opencode.global.dat";
/// The most uids one list keeps.
const CAP: usize = 400;

pub(crate) fn load() -> HashMap<String, Vec<String>> {
    let Some(v) = crate::storage::json(GLOBAL, KEY) else { return HashMap::new() };
    let Some(lists) = v["lists"].as_object() else { return HashMap::new() };
    lists
        .iter()
        .filter_map(|(k, a)| {
            let uids: Vec<String> = a.as_array()?.iter().filter_map(|u| u.as_str().map(str::to_owned)).collect();
            (!uids.is_empty()).then(|| (k.clone(), uids))
        })
        .collect()
}

fn write(s: &mut App, next: HashMap<String, Vec<String>>) {
    if s.persists() {
        let lists: serde_json::Map<String, Value> = next.iter().map(|(k, v)| (k.clone(), json!(v))).collect();
        crate::storage::set_json(GLOBAL, KEY, &json!({ "v": 1, "lists": lists }));
    }
    crate::tabs::sections::state_mut(s).chat_order = Rc::new(next);
}

/// Whether chat `uid` has a place of its own.
pub(crate) fn placed(s: &App, uid: &str) -> bool {
    crate::tabs::sections::state(s).chat_order.values().any(|l| l.iter().any(|u| u == uid))
}

/// Chat `uid` goes back to newest-first.
pub(crate) fn forget(s: &mut App, uid: &str) {
    if !placed(s, uid) {
        return;
    }
    let mut next = (*crate::tabs::sections::state(s).chat_order).clone();
    for l in next.values_mut() {
        l.retain(|u| u != uid);
    }
    next.retain(|_, l| !l.is_empty());
    write(s, next);
}

/// Chat `uid` takes chat `at`'s place in list `key`, whose chats show in the order `shown` (with or
/// without `uid`). Every chat above where it lands keeps the place it shows at; the ones below stay
/// newest-first unless they were placed before.
pub(crate) fn place(s: &mut App, key: &str, uid: &str, at: &str, shown: &[String]) {
    if uid == at {
        return;
    }
    let mut next = (*crate::tabs::sections::state(s).chat_order).clone();
    for l in next.values_mut() {
        l.retain(|u| u != uid);
    }
    let old = next.remove(key).unwrap_or_default();
    // Dragged down, it lands after the chat it's let go on; dragged up (or in from elsewhere), before.
    let down = shown.iter().position(|u| u == uid).zip(shown.iter().position(|u| u == at)).is_some_and(|(a, b)| a < b);
    let mut list: Vec<String> = shown.iter().filter(|u| u.as_str() != uid).cloned().collect();
    let Some(i) = list.iter().position(|u| u == at) else { return };
    list.insert(if down { i + 1 } else { i }, uid.to_owned());
    let last = list.iter().rposition(|u| u == uid || old.contains(u)).unwrap_or(0);
    list.truncate(last + 1);
    // Placed chats that don't show now (running in the tray, hidden) keep their turn among the others.
    let mut fresh = list.into_iter();
    let mut out: Vec<String> = Vec::with_capacity(old.len() + 1);
    for u in old {
        if !shown.contains(&u) {
            out.push(u);
        } else if let Some(n) = fresh.next() {
            out.push(n);
        }
    }
    out.extend(fresh);
    if out.len() > CAP {
        out.truncate(CAP);
    }
    if !out.is_empty() {
        next.insert(key.to_owned(), out);
    }
    next.retain(|_, l| !l.is_empty());
    write(s, next);
}
''')
print("ok", NAV + "chat_order.rs")

edit(NAV + "mod.rs", """pub(crate) mod chat_drag;
""", """pub(crate) mod chat_drag;
pub(crate) mod chat_order;
""")

# ---- 2. The order reaches the list's projection.
edit(NAV + "model.rs", """    pub user_sections: Rc<[UserSection]>,
}""", """    pub user_sections: Rc<[UserSection]>,
    /// Fork (Tornos): chats in a manual position, by list (`chat_order`).
    pub chat_order: Rc<HashMap<String, Vec<String>>>,
}""")
edit(NAV + "model.rs", """            && (Rc::ptr_eq(&self.user_sections, &other.user_sections) || self.user_sections == other.user_sections)
""", """            && (Rc::ptr_eq(&self.user_sections, &other.user_sections) || self.user_sections == other.user_sections)
            && rc_eq(&self.chat_order, &other.chat_order)
""")
edit(NAV + "source.rs", """            .map(|x| UserSection { id: x.id.clone(), name: x.name.clone(), members: x.members.clone(), home: x.home.clone() })
            .collect(),
    }""", """            .map(|x| UserSection { id: x.id.clone(), name: x.name.clone(), members: x.members.clone(), home: x.home.clone() })
            .collect(),
        chat_order: std::rc::Rc::clone(&crate::tabs::sections::state(s).chat_order),
    }""")

# ---- 3. view_model.rs: placed chats first; a project's sections above its other chats.
V = NAV + "view_model.rs"
edit(V, """        list.sort_unstable_by(sort);
        flatten.flatten_roots(list)
    };
""", """        list.sort_unstable_by(sort);
        flatten.flatten_roots(list)
    };
    // Fork (Tornos): list `key`'s chats, the ones a person placed first in their order
    // (`chat_order`), the rest newest first.
    let manual_entries = |key: &str, mut list: Vec<usize>| -> Vec<SessionEntry> {
        match input.chat_order.get(key) {
            Some(order) if !order.is_empty() => {
                let rank: FxHashMap<&str, usize> = order.iter().enumerate().map(|(i, u)| (u.as_str(), i)).collect();
                let at = |i: &usize| rank.get(&*input.sessions[*i].uid).copied().unwrap_or(usize::MAX);
                list.sort_unstable_by(|a, b| at(a).cmp(&at(b)).then_with(|| cmp_recent(a, b)));
                flatten.flatten_roots(list)
            }
            _ => build_entries(list, &cmp_recent),
        }
    };
""")
edit(V, """            specs.push(Spec::sessions(crate::tabs::sections::sessions::list_id(&u.id), SectionKind::User, Some(heading), build_entries(list, &cmp_recent)));""",
     """            let key = crate::tabs::sections::sessions::list_id(&u.id);
            let entries = manual_entries(&key, list);
            specs.push(Spec::sessions(key, SectionKind::User, Some(heading), entries));""")
s = open(V).read()
a = s.index("            // A project (and its sections one level deeper); folded, it holds their sessions itself.\n            macro_rules! push_project {")
b = s.index("            let mut it = ordered.into_iter().peekable();")
if s.count("macro_rules! push_project {") != 1:
    sys.exit("view_model.rs: push_project not found exactly once")
s = s[:a] + '''            // A project: its header, its sections one level deeper, then its other chats (which have
            // no header of their own). Folded, it holds all their sessions itself.
            macro_rules! push_project {
                ($id:expr, $b:expr, $name:expr, $depth:expr) => {{
                    let (id, b, depth): (String, ProjectBucket, u8) = ($id, $b, $depth);
                    let subs = take_subs(&mut user_under, &b);
                    let okey = id["project:".len()..].to_owned();
                    if input.collapsed.contains(&id) {
                        let heading = SectionHeading::Project { server: b.server, project_id: b.project_id, name: $name, shelf: b.shelf };
                        let mut all = b.list;
                        for (_, _, l) in subs {
                            all.extend(l);
                        }
                        let mut spec = Spec::sessions(id, SectionKind::Group, Some(heading), build_entries(all, &cmp_recent));
                        spec.depth = depth;
                        specs.push(spec);
                    } else if subs.is_empty() {
                        let heading = SectionHeading::Project { server: b.server, project_id: b.project_id, name: $name, shelf: b.shelf };
                        let mut spec = Spec::sessions(id, SectionKind::Group, Some(heading), manual_entries(&okey, b.list));
                        spec.depth = depth;
                        specs.push(spec);
                    } else {
                        // The link to its running chats shows only while none of its own are listed.
                        let shelf = if b.list.is_empty() { b.shelf } else { None };
                        let heading = SectionHeading::Project { server: b.server, project_id: b.project_id, name: $name, shelf };
                        let mut spec = Spec::sessions(id, SectionKind::Group, Some(heading), Vec::new());
                        spec.depth = depth;
                        spec.keep = true;
                        specs.push(spec);
                        for (uid, uname, l) in subs {
                            let heading = SectionHeading::User { id: uid.clone(), name: uname };
                            let key = crate::tabs::sections::sessions::list_id(&uid);
                            let entries = manual_entries(&key, l);
                            let mut spec = Spec::sessions(key, SectionKind::User, Some(heading), entries);
                            spec.depth = depth + 1;
                            specs.push(spec);
                        }
                        let mut rest = Spec::sessions(format!("project-rows:{okey}"), SectionKind::Group, None, manual_entries(&okey, b.list));
                        rest.depth = depth;
                        specs.push(rest);
                    }
                }};
            }
''' + s[b:]
open(V, "w").write(s)
print("ok", V, "(push_project)")
# The other places a person's section is listed (top level, Group by Server).
edit(V, """Spec::sessions(crate::tabs::sections::sessions::list_id(&uid), SectionKind::User, Some(heading), build_entries(l, &cmp_recent))""",
     """Spec::sessions(crate::tabs::sections::sessions::list_id(&uid), SectionKind::User, Some(heading), manual_entries(&crate::tabs::sections::sessions::list_id(&uid), l))""", count=3)

# A project's header keeps its other chats' marks (its menu hides them or marks them read).
edit(V, """    if let Some(prev) = prev {
        carry_epochs(prev, &mut sections, dropped);
    }""", """    // Fork (Tornos): a project's header acts on its other chats, listed under its sections.
    for i in 0..sections.len() {
        let (before, rest) = sections.split_at_mut(i);
        let Some(project) = rest[0].id.strip_prefix(super::chat_drag::ROWS) else { continue };
        let (unread, read) = (Rc::clone(&rest[0].unread), Rc::clone(&rest[0].read));
        if let Some(head) = before.iter_mut().rev().find(|x| x.id.strip_prefix("project:") == Some(project))
            && let Some(head) = Rc::get_mut(head)
        {
            head.unread = unread;
            head.read = read;
        }
    }
    if let Some(prev) = prev {
        carry_epochs(prev, &mut sections, dropped);
    }""")

# ---- 4. list.rs: a project's other chats sit close under its sections, drawn as under a project.
L = NAV + "list.rs"
edit(L, """            let above = if first_block { 0.0 } else if section.depth > 0 { 4.0 } else { 12.0 };""",
     """            let above = if first_block { 0.0 } else if section.depth > 0 || section.id.starts_with(super::chat_drag::ROWS) { 4.0 } else { 12.0 };""")
edit(L, """                            || (section.kind == SectionKind::User && section.depth > 0);""",
     """                            || (section.kind == SectionKind::User && section.depth > 0)
                            || section.id.starts_with(super::chat_drag::ROWS);""")

# ---- 5. chat_drag.rs: chats onto chats, section headers onto sections.
C = NAV + "chat_drag.rs"
s = open(C).read()
for must in ("fn section_at(", "fn valid(", "pub(crate) fn user_head(", "pub(crate) fn on_drag("):
    if s.count(must) != 1:
        sys.exit(f"{C}: expected `{must}` once (is 0017 applied?)")
open(C, "w").write(r'''//! Fork (Tornos): dragging in the Recent sidebar. A chat goes onto a project to move there
//! (`move_chat`), onto a section to go in, onto its own project to come out of its section, and onto
//! another chat of its list to take its place (`chat_order`). A section's header goes onto a sibling
//! section to change their order. Pinned rows keep their own drag (`pin_drag`, reordering).
//!
//! A press lifts the row or header after 6 pt. It follows the pointer; the target is the list
//! section under the pointer (its header or one of its chats), else the one whose block the pointer
//! is in. Letting go on a target acts; anywhere else, or Escape, puts it back.

use std::cell::RefCell;

use opencode_kernel::Slot;
use opencode_kit::servers::ServerKey;
use rune::{Drag, Phase, Tx};
use rustc_hash::FxHashMap;

use super::model::{ListView, Row, SectionKind};
use crate::App;

const SLOP: f32 = 6.0;
/// The id prefix of a project's other chats, listed under its sections with no header of their
/// own (`view_model::project`): `project-rows:<server>\0<project id>`.
pub(crate) const ROWS: &str = "project-rows:";

pub(crate) static CHAT_DRAG: Slot<ChatDrag> = Slot::new();
pub(crate) static CHAT_LIVE: Slot<ChatLive> = Slot::new();

/// A project header's drop target: its server, project id and name.
pub(crate) type Head = (String, String, String);

/// Where rows and headers last laid out (read during a drag; reports don't redraw).
#[derive(Default)]
pub(crate) struct ChatLive {
    rows: RefCell<FxHashMap<String, [f32; 4]>>,
    heads: RefCell<FxHashMap<String, ([f32; 4], Option<Head>)>>,
}

#[derive(Clone, Default, PartialEq)]
pub(crate) enum ChatDrag {
    #[default]
    Idle,
    Pressed { uid: String },
    /// Row `uid` (a section's header: its list id, `section:<id>`) follows the pointer, `dx`/`dy`
    /// from where it started (its middle at `mid`); over list section `target`, if it's one to let
    /// go on, and chat `at` there.
    Lifted { uid: String, mid: f32, dx: f32, dy: f32, target: Option<String>, at: Option<String> },
    /// Let go after a drag: the press that follows doesn't open the row or fold the section.
    Dropped { uid: String },
}

/// Row or header `uid`'s offset while it's dragged, and whether it is.
pub(crate) fn offset(s: &App, uid: &str) -> (f32, f32, bool) {
    match s.kernel.slots.get(&CHAT_DRAG) {
        ChatDrag::Lifted { uid: u, dx, dy, .. } if u == uid => (*dx, *dy, true),
        _ => (0.0, 0.0, false),
    }
}

/// Whether section `id`'s header is where the dragged chat or section would go.
pub(crate) fn hot(s: &App, id: &str) -> bool {
    matches!(s.kernel.slots.get(&CHAT_DRAG), ChatDrag::Lifted { target: Some(t), .. } if t == id)
}

pub(crate) fn note_row(s: &App, uid: &str, rect: [f32; 4]) {
    if rect.iter().all(|v| v.is_finite()) && !matches!(s.kernel.slots.untracked(&CHAT_DRAG), ChatDrag::Lifted { .. }) {
        s.kernel.slots.untracked(&CHAT_LIVE).rows.borrow_mut().insert(uid.to_owned(), rect);
    }
}

pub(crate) fn note_head(s: &App, id: &str, rect: [f32; 4], head: Option<Head>) {
    // A header that's being dragged keeps the place it started at.
    let dragged = matches!(s.kernel.slots.untracked(&CHAT_DRAG), ChatDrag::Lifted { uid, .. } if uid == id);
    if rect.iter().all(|v| v.is_finite()) && !dragged {
        s.kernel.slots.untracked(&CHAT_LIVE).heads.borrow_mut().insert(id.to_owned(), (rect, head));
    }
}

/// What's under `y`: the list section (a project's other chats count as the project) and the
/// top-level chat there, unless that's the `dragged` chat itself. Between rows, and over the
/// dragged chat's own slot, the section whose block `y` is in, with no chat.
fn spot(s: &App, y: f32, dragged: &str) -> (Option<String>, Option<String>) {
    let (_, list) = super::cached_view(s);
    let live = s.kernel.slots.untracked(&CHAT_LIVE);
    let (rows, heads) = (live.rows.borrow(), live.heads.borrow());
    let inside = |r: &[f32; 4]| y >= r[1] && y <= r[1] + r[3];
    let named = |id: &str| match id.strip_prefix(ROWS) {
        Some(project) => format!("project:{project}"),
        None => id.to_owned(),
    };
    let mut near: Option<(f32, &str)> = None;
    for sec in &list.sections {
        if matches!(sec.kind, SectionKind::Drafts | SectionKind::Pinned | SectionKind::Working | SectionKind::Archived) {
            continue;
        }
        let head = heads.get(&sec.id).map(|(r, _)| r);
        if head.is_some_and(inside) {
            return (Some(named(&sec.id)), None);
        }
        let mut top = head.map_or(f32::INFINITY, |r| r[1]);
        for row in &sec.rows {
            let Some(r) = rows.get(row.uid()) else { continue };
            // The dragged chat's own slot is part of its list's block, but nothing to land on.
            if row.uid() != dragged && inside(r) {
                let at = matches!(row, Row::Session(sr) if sr.depth == 0).then(|| row.uid().to_owned());
                return (Some(named(&sec.id)), at);
            }
            top = top.min(r[1]);
        }
        if top <= y && near.is_none_or(|(t, _)| top >= t) {
            near = Some((top, &sec.id));
        }
    }
    (near.map(|(_, id)| named(id)), None)
}

/// Whether dropping chat `uid` (of project section `own`) on list section `sec`, on chat `at` if
/// any, does something: another section, another project, its own project while it's in a section,
/// or a chat whose place it can take.
fn valid(s: &App, uid: &str, own: &str, sec: &str, at: Option<&str>) -> bool {
    let doc = &crate::tabs::sections::state(s).doc;
    if let Some(doc_id) = sec.strip_prefix("section:") {
        return doc.get(doc_id).is_some() && (at.is_some() || doc.section_of(uid).is_none_or(|x| x.id != doc_id));
    }
    let is_project = s.kernel.slots.untracked(&CHAT_LIVE).heads.borrow().get(sec).is_some_and(|(_, h)| h.is_some());
    is_project && (sec != own || at.is_some() || doc.section_of(uid).is_some())
}

/// The top-level chats of the list that shows chat `at`, in the order they show.
fn shown_with(s: &App, at: &str) -> Vec<String> {
    let (_, list) = super::cached_view(s);
    list.sections
        .iter()
        .filter(|sec| !matches!(sec.kind, SectionKind::Drafts | SectionKind::Pinned | SectionKind::Working | SectionKind::Archived))
        .find(|sec| sec.rows.iter().any(|r| r.uid() == at))
        .map(|sec| sec.rows.iter().filter(|r| matches!(r, Row::Session(sr) if sr.depth == 0)).map(|r| r.uid().to_owned()).collect())
        .unwrap_or_default()
}

/// Chat `uid` into section `id`, pinning an automatically placed section to its project first.
fn add_to_section(s: &mut App, uid: &str, id: &str) {
    let Some(sec) = crate::tabs::sections::state(s).doc.get(id).cloned() else { return };
    if sec.home.is_none()
        && let Some(home) = super::move_chat::section_project(s, id)
        && super::move_chat::chat_project(s, uid) != Some(home.clone())
    {
        crate::tabs::sections::sessions::set_home(s, id, Some(format!("{}\0{}", home.0.as_str(), home.1)));
    }
    crate::tabs::sections::sessions::add(s, uid, id);
    crate::status_toast::succeed(s, format!("Added to {}", sec.name), "");
}

/// The header list section `id` sits under (empty at the top level).
fn parent(list: &ListView, id: &str) -> Option<String> {
    let i = list.sections.iter().position(|x| x.id == id)?;
    let depth = list.sections[i].depth;
    if depth == 0 {
        return Some(String::new());
    }
    Some(list.sections[..i].iter().rev().find(|x| x.depth < depth).map(|x| x.id.clone()).unwrap_or_default())
}

/// Whether section `id` (a list id) can be let go on list section `on`: another of a person's
/// sections under the same header.
fn sibling(s: &App, id: &str, on: &str) -> bool {
    let (_, list) = super::cached_view(s);
    on != id && on.starts_with("section:") && parent(&list, id).is_some_and(|p| parent(&list, on) == Some(p))
}

/// A section header in Recent, as a drop target and a thing to drag: where it is, lit while a chat
/// or section would go on it, following the pointer while it's dragged.
pub(crate) fn user_head(s: &App, p: &opencode_ui::palette::Pal, list_id: &str, inner: rune::El) -> rune::El {
    let id = list_id.to_owned();
    let (_, dy, lifted) = offset(s, list_id);
    let node = rune::el()
        .key(format!("nav-drop-{list_id}"))
        .w_full()
        .radius(6.0)
        .fill(if hot(s, list_id) { p.pressed } else { rune::Color::TRANSPARENT })
        .child(inner)
        .on_layout_tx(move |s: &mut App, rect: [f32; 4], tx: &mut Tx| {
            tx.live_only();
            note_head(s, &id, rect, None);
        })
        .offset(0.0, dy);
    if lifted {
        node.raise().offset_motion(rune::Anim::INSTANT)
    } else {
        node.offset_motion(crate::view::sidebar::row_motion::GLIDE)
    }
}

/// Swallows the press that ends a drag on row or header `uid`.
pub(crate) fn take_press(s: &mut App, uid: &str) -> bool {
    if matches!(s.kernel.slots.untracked(&CHAT_DRAG), ChatDrag::Dropped { uid: u } if u == uid) {
        *s.kernel.slots.get_mut(&CHAT_DRAG) = ChatDrag::Idle;
        return true;
    }
    false
}

/// Clears a drop no press consumed, on the next tick.
pub(crate) fn poll(s: &mut App) -> bool {
    if !matches!(s.kernel.slots.untracked(&CHAT_DRAG), ChatDrag::Dropped { .. }) {
        return false;
    }
    *s.kernel.slots.get_mut(&CHAT_DRAG) = ChatDrag::Idle;
    true
}

/// A chat row's `on_drag`: chat `id` on `server`, in section `own` (its project's).
pub(crate) fn on_drag(s: &mut App, uid: &str, server: &ServerKey, id: &str, own: &str, d: &mut Drag, tx: &mut Tx) {
    if tx.button() != rune::PointerButton::Primary {
        return;
    }
    match d.phase {
        Phase::Down => {
            let mods = tx.mods();
            *s.kernel.slots.get_mut(&CHAT_DRAG) = if mods.cmd || mods.shift { ChatDrag::Idle } else { ChatDrag::Pressed { uid: uid.to_owned() } };
        }
        Phase::Move => {
            let state = s.kernel.slots.untracked(&CHAT_DRAG).clone();
            let mid = match state {
                ChatDrag::Pressed { uid: ref u } if u == uid => {
                    if d.dx.hypot(d.dy) < SLOP {
                        return;
                    }
                    let rows = s.kernel.slots.untracked(&CHAT_LIVE).rows.borrow().get(uid).copied();
                    let Some(r) = rows else { return };
                    r[1] + r[3] * 0.5
                }
                ChatDrag::Lifted { uid: ref u, mid, .. } if u == uid => mid,
                _ => return,
            };
            let (sec, at) = spot(s, mid + d.dy, uid);
            let target = sec.filter(|sec| valid(s, uid, own, sec, at.as_deref()));
            let at = at.filter(|_| target.is_some());
            *s.kernel.slots.get_mut(&CHAT_DRAG) = ChatDrag::Lifted { uid: uid.to_owned(), mid, dx: d.dx, dy: d.dy, target, at };
            tx.animated();
        }
        Phase::Up => {
            let state = s.kernel.slots.untracked(&CHAT_DRAG).clone();
            match state {
                ChatDrag::Lifted { uid: u, target, at, .. } if u == uid => {
                    *s.kernel.slots.get_mut(&CHAT_DRAG) = ChatDrag::Dropped { uid: u };
                    tx.animated();
                    tx.wake_after(std::time::Duration::ZERO);
                    if d.cancelled() {
                        return;
                    }
                    let Some(t) = target else { return };
                    // The list as it shows now, before the chat changes section.
                    let shown = at.as_deref().map(|at| shown_with(s, at)).unwrap_or_default();
                    if let Some(doc_id) = t.strip_prefix("section:") {
                        if crate::tabs::sections::state(s).doc.section_of(uid).is_none_or(|x| x.id != doc_id) {
                            add_to_section(s, uid, doc_id);
                        }
                        match &at {
                            Some(at) => super::chat_order::place(s, &t, uid, at, &shown),
                            None => super::chat_order::forget(s, uid),
                        }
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
                        return;
                    }
                    match &at {
                        Some(at) => super::chat_order::place(s, &own["project:".len()..], uid, at, &shown),
                        None => super::chat_order::forget(s, uid),
                    }
                    if in_section {
                        crate::status_toast::succeed(s, "Taken out of its section", "");
                    }
                }
                _ => *s.kernel.slots.get_mut(&CHAT_DRAG) = ChatDrag::Idle,
            }
        }
    }
}

/// A section header's `on_drag` in Recent (`list_id`: `section:<id>`): let go on a sibling section,
/// it takes that one's place among the sections.
pub(crate) fn on_section_drag(s: &mut App, list_id: &str, d: &mut Drag, tx: &mut Tx) {
    if tx.button() != rune::PointerButton::Primary {
        return;
    }
    match d.phase {
        Phase::Down => *s.kernel.slots.get_mut(&CHAT_DRAG) = ChatDrag::Pressed { uid: list_id.to_owned() },
        Phase::Move => {
            let state = s.kernel.slots.untracked(&CHAT_DRAG).clone();
            let mid = match state {
                ChatDrag::Pressed { uid: ref u } if u == list_id => {
                    if d.dx.hypot(d.dy) < SLOP {
                        return;
                    }
                    let head = s.kernel.slots.untracked(&CHAT_LIVE).heads.borrow().get(list_id).map(|(r, _)| *r);
                    let Some(r) = head else { return };
                    r[1] + r[3] * 0.5
                }
                ChatDrag::Lifted { uid: ref u, mid, .. } if u == list_id => mid,
                _ => return,
            };
            let target = spot(s, mid + d.dy, list_id).0.filter(|on| sibling(s, list_id, on));
            *s.kernel.slots.get_mut(&CHAT_DRAG) = ChatDrag::Lifted { uid: list_id.to_owned(), mid, dx: 0.0, dy: d.dy, target, at: None };
            tx.animated();
        }
        Phase::Up => {
            let state = s.kernel.slots.untracked(&CHAT_DRAG).clone();
            match state {
                ChatDrag::Lifted { uid: u, target, .. } if u == list_id => {
                    *s.kernel.slots.get_mut(&CHAT_DRAG) = ChatDrag::Dropped { uid: u };
                    tx.animated();
                    tx.wake_after(std::time::Duration::ZERO);
                    if d.cancelled() {
                        return;
                    }
                    if let Some(on) = target
                        && let (Some(id), Some(on)) = (list_id.strip_prefix("section:"), on.strip_prefix("section:"))
                    {
                        crate::tabs::sections::sessions::reorder(s, id, on);
                    }
                }
                _ => *s.kernel.slots.get_mut(&CHAT_DRAG) = ChatDrag::Idle,
            }
        }
    }
}
''')
print("ok", C)

# ---- 6. Sections change order; their header in Recent drags.
SS = D + "tabs/sections/sessions.rs"
s = open(SS).read().rstrip("\n")
if "pub fn reorder(" in s:
    sys.exit(f"{SS}: reorder already there")
s += '''

/// Fork: section `id` takes section `on`'s place among the sections (after it when it came from
/// above, before it when from below), which is the order Recent lists a project's sections in.
pub fn reorder(s: &mut App, id: &str, on: &str) {
    let secs = &state(s).doc.sections;
    let (Some(from), Some(to)) = (secs.iter().position(|x| x.id == id), secs.iter().position(|x| x.id == on)) else { return };
    if from == to {
        return;
    }
    update(s, |d| {
        let sec = d.sections.remove(from);
        d.sections.insert(to.min(d.sections.len()), sec);
    });
}
'''
open(SS, "w").write(s)
print("ok", SS)

H = D + "view/sidebar/sections/header.rs"
edit(H, """    let (toggle_id, rename_id, menu_id) = (id.to_owned(), id.to_owned(), id.to_owned());""",
     """    let (toggle_id, rename_id, menu_id) = (id.to_owned(), id.to_owned(), id.to_owned());
    // Fork (Tornos): the header drags onto a sibling section to change their order (`chat_drag`).
    let (press_id, drag_id) = (sec::sessions::list_id(id), sec::sessions::list_id(id));""")
edit(H, """        .on_press(move |s: &mut App, _: &mut Tx| sec::sessions::fold(s, &toggle_id))
        .on_double_press(""", """        .on_press(move |s: &mut App, _: &mut Tx| {
            if !crate::shell::navigation::chat_drag::take_press(s, &press_id) {
                sec::sessions::fold(s, &toggle_id);
            }
        })
        .on_drag(move |s: &mut App, d: &mut Drag, tx: &mut Tx| crate::shell::navigation::chat_drag::on_section_drag(s, &drag_id, d, tx))
        .on_double_press(""")

# ---- 7. Reset position; a moved chat leaves its place.
R = NAV + "row_actions.rs"
edit(R, """    if !archived && !id.is_empty() && !move_targets.is_empty() {
        menu = menu.submenu("mv", "Move to project", move_menu);
    }
""", """    if !archived && !id.is_empty() && !move_targets.is_empty() {
        menu = menu.submenu("mv", "Move to project", move_menu);
    }
    // Fork (Tornos): a chat dragged into a place of its own goes back to newest-first.
    if super::chat_order::placed(s, uid) {
        menu = menu.item(Item::new("order:reset", "Reset position"));
    }
""")
edit(R, """            "pin-down" => super::pin_drag::move_by(s, &srv, &sid, 1),
""", """            "pin-down" => super::pin_drag::move_by(s, &srv, &sid, 1),
            "order:reset" => super::chat_order::forget(s, &suid),
""")
edit(NAV + "move_chat.rs", """    let same = from == to;
    let (from, to, id, project, name) = (from.clone(), to.clone(), id.to_owned(), project.to_owned(), name.to_owned());""",
     """    let same = from == to;
    super::chat_order::forget(s, &crate::tabs::session_uid(from, id));
    let (from, to, id, project, name) = (from.clone(), to.clone(), id.to_owned(), project.to_owned(), name.to_owned());""")

# ---- Guard: every Slot declared in the drag code is registered (an unregistered slot crashes at first read).
reg = subprocess.run(["grep", "-rh", "register_slot", "packages/desktop/apps/desktop/src"], capture_output=True, text=True).stdout
for f in (C, NAV + "chat_order.rs"):
    for name in re.findall(r"static (\w+): Slot<", open(f).read()):
        if f"::{name})" not in reg:
            sys.exit(f"{f}: slot {name} is declared but never registered")
print("ok slots registered")
