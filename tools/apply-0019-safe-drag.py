#!/usr/bin/env python3
"""Fork patch 0019 generator: safe drag-to-move.

1. Dropping a chat on another project asks first, in a small menu at the drop point:
   Move "<title>" to <Area > Project>[ on <server>]?  Move / Cancel. Move is lit, so Enter
   moves; Escape or a click outside cancels and nothing changes. Into or out of a section and
   reordering stay instant. Right-click > Move to project is unchanged.
2. Drop targets come from rows and headers that are in the tree now: each one says when it mounts
   and unmounts, so one that scrolled or folded out of view is no target, and rows keep reporting
   where they are while a drag is on (only the dragged one keeps its starting place). A pointer
   outside the list's viewport has no target.
Run from the upstream checkout root after 0001-0018. Anchors must match exactly once.
"""
import re
import subprocess
import sys

P = "packages/desktop/"
D = P + "apps/desktop/src/shell/"
NAV = D + "navigation/"


def edit(path, old, new, count=1):
    s = open(path).read()
    if s.count(old) != count:
        sys.exit(f"{path}: anchor found {s.count(old)} times, expected {count}:\n{old[:200]}")
    open(path, "w").write(s.replace(old, new))
    print("ok", path)


# ---- 1. A drawn menu can open with a row lit (Enter picks it).
edit(P + "crates/opencode-ui/src/popup/menu.rs", """    pub fn item(mut self, item: Item) -> Menu {""",
     """    /// Fork (Tornos): row `id` is lit when the menu opens, so Return picks it.
    pub fn lit(mut self, id: impl Into<String>) -> Menu {
        self.selected = Some(id.into());
        self
    }

    pub fn item(mut self, item: Item) -> Menu {""")

# ---- 2. chat_drag.rs: targets that are mounted and in view; a move asks first.
C = NAV + "chat_drag.rs"
s = open(C).read()
for must in ("fn spot(", "pub(crate) fn on_section_drag(", "pub(crate) const ROWS: &str"):
    if s.count(must) != 1:
        sys.exit(f"{C}: expected `{must}` once (is 0018 applied?)")
open(C, "w").write(r'''//! Fork (Tornos): dragging in the Recent sidebar. A chat goes onto a project to move there
//! (`move_chat`, after asking), onto a section to go in, onto its own project to come out of its
//! section, and onto another chat of its list to take its place (`chat_order`). A section's header
//! goes onto a sibling section to change their order. Pinned rows keep their own drag (`pin_drag`,
//! reordering).
//!
//! A press lifts the row or header after 6 pt. It follows the pointer; the target is the list
//! section under the pointer (its header or one of its chats), else the one whose block the pointer
//! is in. Only rows and headers in the tree now count, inside the list's viewport. Letting go on a
//! target acts; anywhere else, or Escape, puts it back.

use std::cell::{Cell, RefCell};

use opencode_kernel::Slot;
use opencode_kit::servers::ServerKey;
use rune::{Drag, Phase, Tx};
use rustc_hash::FxHashMap;

use super::model::{ListView, Row, SectionKind};
use crate::App;
use crate::popup::{Item, Menu, PopupAnchor};

const SLOP: f32 = 6.0;
/// The id prefix of a project's other chats, listed under its sections with no header of their
/// own (`view_model::project`): `project-rows:<server>\0<project id>`.
pub(crate) const ROWS: &str = "project-rows:";

pub(crate) static CHAT_DRAG: Slot<ChatDrag> = Slot::new();
pub(crate) static CHAT_LIVE: Slot<ChatLive> = Slot::new();

/// A project header's drop target: its server, project id and name.
pub(crate) type Head = (String, String, String);

/// Where a row or header last laid out, and how many of it are in the tree (one, or none once it
/// scrolled, folded or moved out; two for a moment while it changes section).
#[derive(Clone, Copy, Default)]
struct Seen {
    rect: [f32; 4],
    live: u32,
}

/// Where rows and headers last laid out (read during a drag; reports don't redraw).
#[derive(Default)]
pub(crate) struct ChatLive {
    rows: RefCell<FxHashMap<String, Seen>>,
    heads: RefCell<FxHashMap<String, (Seen, Option<Head>)>>,
    /// The list's viewport, in window points.
    view: Cell<Option<[f32; 4]>>,
    /// Whether any row or header has said it mounted. Until one has, every rect counts.
    mounts: Cell<bool>,
}

impl ChatLive {
    fn alive(&self, seen: &Seen) -> bool {
        seen.live > 0 || !self.mounts.get()
    }

    /// Row `uid`'s rect, while it's in the tree.
    fn row(&self, uid: &str) -> Option<[f32; 4]> {
        self.rows.borrow().get(uid).filter(|x| self.alive(x)).map(|x| x.rect)
    }

    /// Header `id`'s rect, while it's in the tree.
    fn head(&self, id: &str) -> Option<[f32; 4]> {
        self.heads.borrow().get(id).filter(|(x, _)| self.alive(x)).map(|(x, _)| x.rect)
    }

    /// Forgets what left the tree. Not while handlers of one frame may still pair an unmount with
    /// a mount: only when a press starts a drag.
    fn sweep(&self) {
        if self.mounts.get() {
            self.rows.borrow_mut().retain(|_, x| x.live > 0);
            self.heads.borrow_mut().retain(|_, (x, _)| x.live > 0);
        }
    }
}

/// What a drop on another project asks before it moves the chat.
#[derive(Clone, PartialEq)]
pub(crate) struct Ask {
    uid: String,
    server: ServerKey,
    id: String,
    to: String,
    project: String,
    name: String,
    /// The pointer where the chat was let go, in window points.
    at: [f32; 2],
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
    /// Let go after a drag: the press that follows doesn't open the row or fold the section. `ask`:
    /// it was let go on another project, which the next tick asks about.
    Dropped { uid: String, ask: Option<Ask> },
    /// The press was swallowed; the next tick asks.
    Asking(Ask),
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

/// Whether `uid` (a row, or a header's id) is the one being dragged: it keeps the place it started at.
fn dragged(s: &App, uid: &str) -> bool {
    matches!(s.kernel.slots.untracked(&CHAT_DRAG), ChatDrag::Lifted { uid: u, .. } if u == uid)
}

pub(crate) fn note_row(s: &App, uid: &str, rect: [f32; 4]) {
    if rect.iter().all(|v| v.is_finite()) && !dragged(s, uid) {
        s.kernel.slots.untracked(&CHAT_LIVE).rows.borrow_mut().entry(uid.to_owned()).or_default().rect = rect;
    }
}

/// Row `uid` came into the tree (`on`) or left it.
pub(crate) fn row_mounted(s: &App, uid: &str, on: bool) {
    let live = s.kernel.slots.untracked(&CHAT_LIVE);
    live.mounts.set(true);
    let mut rows = live.rows.borrow_mut();
    let seen = rows.entry(uid.to_owned()).or_default();
    seen.live = if on { seen.live + 1 } else { seen.live.saturating_sub(1) };
}

pub(crate) fn note_head(s: &App, id: &str, rect: [f32; 4], head: Option<Head>) {
    if rect.iter().all(|v| v.is_finite()) && !dragged(s, id) {
        let mut heads = s.kernel.slots.untracked(&CHAT_LIVE).heads.borrow_mut();
        let entry = heads.entry(id.to_owned()).or_default();
        entry.0.rect = rect;
        entry.1 = head;
    }
}

/// Header `id` came into the tree (`on`) or left it.
pub(crate) fn head_mounted(s: &App, id: &str, on: bool) {
    let live = s.kernel.slots.untracked(&CHAT_LIVE);
    live.mounts.set(true);
    let mut heads = live.heads.borrow_mut();
    let seen = &mut heads.entry(id.to_owned()).or_default().0;
    seen.live = if on { seen.live + 1 } else { seen.live.saturating_sub(1) };
}

/// The list's viewport, in window points.
pub(crate) fn note_view(s: &App, rect: [f32; 4]) {
    if rect.iter().all(|v| v.is_finite()) {
        s.kernel.slots.untracked(&CHAT_LIVE).view.set(Some(rect));
    }
}

/// What's under `y`: the list section (a project's other chats count as the project) and the
/// top-level chat there, unless that's the `dragged` chat itself. Between rows, and over the
/// dragged chat's own slot, the section whose block `y` is in, with no chat. Nothing outside the
/// list's viewport; rows and headers that aren't in the tree don't count.
fn spot(s: &App, y: f32, dragged: &str) -> (Option<String>, Option<String>) {
    let (_, list) = super::cached_view(s);
    let live = s.kernel.slots.untracked(&CHAT_LIVE);
    if live.view.get().is_some_and(|v| y < v[1] || y > v[1] + v[3]) {
        return (None, None);
    }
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
        let head = live.head(&sec.id);
        if head.as_ref().is_some_and(inside) {
            return (Some(named(&sec.id)), None);
        }
        let mut top = head.map_or(f32::INFINITY, |r| r[1]);
        for row in &sec.rows {
            let Some(r) = live.row(row.uid()) else { continue };
            // The dragged chat's own slot is part of its list's block, but nothing to land on.
            if row.uid() != dragged && inside(&r) {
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
    let (id, mount_id, unmount_id) = (list_id.to_owned(), list_id.to_owned(), list_id.to_owned());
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
        .on_mount(move |s: &mut App, tx: &mut Tx| {
            tx.live_only();
            head_mounted(s, &mount_id, true);
        })
        .on_unmount(move |s: &mut App, tx: &mut Tx| {
            tx.live_only();
            head_mounted(s, &unmount_id, false);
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
    let ask = match s.kernel.slots.untracked(&CHAT_DRAG) {
        ChatDrag::Dropped { uid: u, ask } if u == uid => ask.clone(),
        _ => return false,
    };
    *s.kernel.slots.get_mut(&CHAT_DRAG) = ask.map_or(ChatDrag::Idle, ChatDrag::Asking);
    true
}

/// On the next tick after a drop: clears it if no press consumed it, and asks about a move.
pub(crate) fn poll(s: &mut App, tx: &mut Tx) -> bool {
    let ask = match s.kernel.slots.untracked(&CHAT_DRAG) {
        ChatDrag::Dropped { ask, .. } => ask.clone(),
        ChatDrag::Asking(ask) => Some(ask.clone()),
        _ => return false,
    };
    *s.kernel.slots.get_mut(&CHAT_DRAG) = ChatDrag::Idle;
    if let Some(ask) = ask {
        confirm_move(s, ask, tx);
    }
    true
}

/// Asks before a dropped chat moves to another project (it's re-created there and the original
/// deleted): a small menu where it was let go, Move lit. Anything but Move changes nothing.
fn confirm_move(s: &mut App, ask: Ask, tx: &mut Tx) {
    let (input, _) = super::cached_view(s);
    let title = input.sessions.iter().find(|x| &*x.uid == ask.uid.as_str()).map(|x| x.title.trim().to_owned()).unwrap_or_default();
    let title = if title.is_empty() {
        "this chat".to_owned()
    } else if title.chars().count() > 48 {
        format!("\u{201c}{}\u{2026}\u{201d}", title.chars().take(48).collect::<String>().trim_end())
    } else {
        format!("\u{201c}{title}\u{201d}")
    };
    let project = input
        .projects
        .iter()
        .find(|p| p.server.as_str() == ask.to.as_str() && &*p.id == ask.project.as_str())
        .map_or_else(|| ask.name.clone(), |p| p.name.to_string());
    let server = (input.servers.len() > 1).then(|| input.servers.iter().find(|x| x.key.as_str() == ask.to.as_str()).map(|x| x.name.clone())).flatten();
    let question = match server {
        Some(server) => format!("Move {title} to {project} on {server}?"),
        None => format!("Move {title} to {project}?"),
    };
    let menu = Menu::new(question.clone())
        .min_width(220.0)
        .group(question)
        .item(Item::new("drag-move:yes", "Move"))
        .item(Item::new("drag-move:no", "Cancel"))
        .lit("drag-move:yes");
    tx.instant();
    let at = PopupAnchor::Point(ask.at[0], ask.at[1]);
    crate::popup::open(s, menu, at, tx, move |s: &mut App, picked, tx| {
        tx.instant();
        if picked != Some("drag-move:yes") {
            return;
        }
        if crate::tabs::sections::state(s).doc.section_of(&ask.uid).is_some() {
            crate::tabs::sections::sessions::remove(s, &ask.uid);
        }
        let to = ServerKey(std::sync::Arc::from(ask.to.as_str()));
        super::move_chat::start(s, &ask.server, &ask.id, &to, &ask.project, &ask.name);
    });
}

/// A chat row's `on_drag`: chat `id` on `server`, in section `own` (its project's).
pub(crate) fn on_drag(s: &mut App, uid: &str, server: &ServerKey, id: &str, own: &str, d: &mut Drag, tx: &mut Tx) {
    if tx.button() != rune::PointerButton::Primary {
        return;
    }
    match d.phase {
        Phase::Down => {
            let mods = tx.mods();
            s.kernel.slots.untracked(&CHAT_LIVE).sweep();
            *s.kernel.slots.get_mut(&CHAT_DRAG) = if mods.cmd || mods.shift { ChatDrag::Idle } else { ChatDrag::Pressed { uid: uid.to_owned() } };
        }
        Phase::Move => {
            let state = s.kernel.slots.untracked(&CHAT_DRAG).clone();
            let mid = match state {
                ChatDrag::Pressed { uid: ref u } if u == uid => {
                    if d.dx.hypot(d.dy) < SLOP {
                        return;
                    }
                    let Some(r) = s.kernel.slots.untracked(&CHAT_LIVE).row(uid) else { return };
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
                    *s.kernel.slots.get_mut(&CHAT_DRAG) = ChatDrag::Dropped { uid: u, ask: None };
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
                    if t != own {
                        // Another project: a move, which asks first (on the next tick, once the
                        // press that ends this drag is out of the way). Nothing changes until then.
                        let head = s.kernel.slots.untracked(&CHAT_LIVE).heads.borrow().get(&t).and_then(|(_, h)| h.clone());
                        if let Some((to, project, name)) = head {
                            let ask = Ask { uid: uid.to_owned(), server: server.clone(), id: id.to_owned(), to, project, name, at: d.window };
                            *s.kernel.slots.get_mut(&CHAT_DRAG) = ChatDrag::Dropped { uid: uid.to_owned(), ask: Some(ask) };
                        }
                        return;
                    }
                    let in_section = crate::tabs::sections::state(s).doc.section_of(uid).is_some();
                    if in_section {
                        crate::tabs::sections::sessions::remove(s, uid);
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
        Phase::Down => {
            s.kernel.slots.untracked(&CHAT_LIVE).sweep();
            *s.kernel.slots.get_mut(&CHAT_DRAG) = ChatDrag::Pressed { uid: list_id.to_owned() };
        }
        Phase::Move => {
            let state = s.kernel.slots.untracked(&CHAT_DRAG).clone();
            let mid = match state {
                ChatDrag::Pressed { uid: ref u } if u == list_id => {
                    if d.dx.hypot(d.dy) < SLOP {
                        return;
                    }
                    let Some(r) = s.kernel.slots.untracked(&CHAT_LIVE).head(list_id) else { return };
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
                    *s.kernel.slots.get_mut(&CHAT_DRAG) = ChatDrag::Dropped { uid: u, ask: None };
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

edit(NAV + "mod.rs", """            changed |= chat_drag::poll(s);""", """            changed |= chat_drag::poll(s, tx);""")

# ---- 3. Rows and project headers say when they come and go; the list says where its viewport is.
edit(NAV + "row.rs", """    let (rect_uid, drag_uid, srv, sid, own) = (uid.to_owned(), uid.to_owned(), server.clone(), id.to_owned(), own.to_owned());
    let row_el = row_el
        .on_layout_tx(move |s: &mut App, rect: [f32; 4], tx: &mut Tx| {
            tx.live_only();
            super::chat_drag::note_row(s, &rect_uid, rect);
        })""", """    let (rect_uid, drag_uid, srv, sid, own) = (uid.to_owned(), uid.to_owned(), server.clone(), id.to_owned(), own.to_owned());
    let (mount_uid, unmount_uid) = (uid.to_owned(), uid.to_owned());
    let row_el = row_el
        .on_layout_tx(move |s: &mut App, rect: [f32; 4], tx: &mut Tx| {
            tx.live_only();
            super::chat_drag::note_row(s, &rect_uid, rect);
        })
        .on_mount(move |s: &mut App, tx: &mut Tx| {
            tx.live_only();
            super::chat_drag::row_mounted(s, &mount_uid, true);
        })
        .on_unmount(move |s: &mut App, tx: &mut Tx| {
            tx.live_only();
            super::chat_drag::row_mounted(s, &unmount_uid, false);
        })""")
edit(NAV + "list/section.rs", """        let drop_id = sec.id.clone();
        if drop_hot {
            hdr = hdr.fill(p.pressed).radius(6.0);
        }
        hdr.on_layout_tx(move |s: &mut App, rect: [f32; 4], tx: &mut Tx| {
            tx.live_only();
            super::super::chat_drag::note_head(s, &drop_id, rect, drop_head.clone());
        })""", """        let (drop_id, mount_id, unmount_id) = (sec.id.clone(), sec.id.clone(), sec.id.clone());
        if drop_hot {
            hdr = hdr.fill(p.pressed).radius(6.0);
        }
        hdr.on_layout_tx(move |s: &mut App, rect: [f32; 4], tx: &mut Tx| {
            tx.live_only();
            super::super::chat_drag::note_head(s, &drop_id, rect, drop_head.clone());
        })
        .on_mount(move |s: &mut App, tx: &mut Tx| {
            tx.live_only();
            super::super::chat_drag::head_mounted(s, &mount_id, true);
        })
        .on_unmount(move |s: &mut App, tx: &mut Tx| {
            tx.live_only();
            super::super::chat_drag::head_mounted(s, &unmount_id, false);
        })""")
edit(NAV + "list.rs", """    let viewport = col().grow(1.0).shrink().min_h(0.0).ml(-GUTTER);
    let scroller = opencode_ui::scroller::scroller(SCROLL_KEY)""", """    // Fork (Tornos): where the list shows, for drags (`chat_drag`): nothing outside it is a target.
    let viewport = col().grow(1.0).shrink().min_h(0.0).ml(-GUTTER).on_layout_tx(|s: &mut App, rect: [f32; 4], tx: &mut Tx| {
        tx.live_only();
        super::chat_drag::note_view(s, rect);
    });
    let scroller = opencode_ui::scroller::scroller(SCROLL_KEY)""")

# ---- Guard: every Slot declared in the drag code is registered (an unregistered slot crashes at first read).
reg = subprocess.run(["grep", "-rh", "register_slot", "packages/desktop/apps/desktop/src"], capture_output=True, text=True).stdout
for name in re.findall(r"static (\w+): Slot<", open(C).read()):
    if f"::{name})" not in reg:
        sys.exit(f"{C}: slot {name} is declared but never registered")
print("ok slots registered")
