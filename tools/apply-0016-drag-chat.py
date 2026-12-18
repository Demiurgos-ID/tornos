#!/usr/bin/env python3
"""Fork patch 0016 generator: drag a chat onto a project to move it; New project on the area's server.

Recent sidebar, Group by Project: press a chat (not a pinned one; those reorder by dragging) and
drag it. It follows the pointer; the project whose block the pointer is in (its header, or below it
until the next header) lights up; letting go there moves the chat with 0014's move (same server or
another). Its own project, an area or server header, or Escape: nothing happens. The click a drag
ends with doesn't open the chat.
Also: right-click an area > New project... now creates on the server the area is under (it was the
active server).
Run from the upstream checkout root after 0001-0015. Anchors must match exactly once.
"""
import sys

NAV = "packages/desktop/apps/desktop/src/shell/navigation/"


def edit(path, old, new):
    p = NAV + path
    s = open(p).read()
    if s.count(old) != 1:
        sys.exit(f"{p}: anchor found {s.count(old)} times, expected 1:\n{old[:200]}")
    open(p, "w").write(s.replace(old, new))
    print("ok", p)


open(NAV + "chat_drag.rs", "w").write(r'''//! Fork (Tornos): drag a chat in the Recent sidebar onto a project to move it there
//! (`move_chat`). Pinned rows keep their own drag (`pin_drag`, reordering).
//!
//! A press lifts the row after 6 pt. It follows the pointer; the target is the project header
//! nearest above the pointer among the headers on screen (so anywhere in a project's block counts).
//! Letting go over another project moves the chat; anywhere else, or Escape, puts it back.

use std::cell::RefCell;

use opencode_kernel::Slot;
use opencode_kit::servers::ServerKey;
use rune::{Drag, Phase, Tx};
use rustc_hash::FxHashMap;

use crate::App;

const SLOP: f32 = 6.0;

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
    /// Row `uid` follows the pointer, `dx`/`dy` from where it started (its middle at `mid`); over
    /// header `target` (a project section's id), if any.
    Lifted { uid: String, mid: f32, dx: f32, dy: f32, target: Option<String> },
    /// Let go after a drag: the press that follows doesn't open the row.
    Dropped { uid: String },
}

/// Row `uid`'s offset while it's dragged, and whether it is.
pub(crate) fn offset(s: &App, uid: &str) -> (f32, f32, bool) {
    match s.kernel.slots.get(&CHAT_DRAG) {
        ChatDrag::Lifted { uid: u, dx, dy, .. } if u == uid => (*dx, *dy, true),
        _ => (0.0, 0.0, false),
    }
}

/// Whether section `id`'s header is where the dragged chat would go.
pub(crate) fn hot(s: &App, id: &str) -> bool {
    matches!(s.kernel.slots.get(&CHAT_DRAG), ChatDrag::Lifted { target: Some(t), .. } if t == id)
}

pub(crate) fn note_row(s: &App, uid: &str, rect: [f32; 4]) {
    if rect.iter().all(|v| v.is_finite()) && !matches!(s.kernel.slots.untracked(&CHAT_DRAG), ChatDrag::Lifted { .. }) {
        s.kernel.slots.untracked(&CHAT_LIVE).rows.borrow_mut().insert(uid.to_owned(), rect);
    }
}

pub(crate) fn note_head(s: &App, id: &str, rect: [f32; 4], head: Option<Head>) {
    if rect.iter().all(|v| v.is_finite()) {
        s.kernel.slots.untracked(&CHAT_LIVE).heads.borrow_mut().insert(id.to_owned(), (rect, head));
    }
}

/// The header (section id, drop target) nearest above `y` among the sections listed now.
fn header_at(s: &App, y: f32) -> Option<(String, Option<Head>)> {
    let (_, list) = super::cached_view(s);
    let live = s.kernel.slots.untracked(&CHAT_LIVE);
    let heads = live.heads.borrow();
    list.sections
        .iter()
        .filter_map(|sec| heads.get(&sec.id).map(|(r, h)| (sec.id.clone(), r[1], h.clone())))
        .filter(|(_, top, _)| *top <= y)
        .max_by(|a, b| a.1.total_cmp(&b.1))
        .map(|(id, _, h)| (id, h))
}

/// Swallows the press that ends a drag on row `uid`.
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
            let target = header_at(s, mid + d.dy).and_then(|(sec, head)| head.map(|_| sec)).filter(|sec| sec != own);
            *s.kernel.slots.get_mut(&CHAT_DRAG) = ChatDrag::Lifted { uid: uid.to_owned(), mid, dx: d.dx, dy: d.dy, target };
            tx.animated();
        }
        Phase::Up => {
            let state = s.kernel.slots.untracked(&CHAT_DRAG).clone();
            match state {
                ChatDrag::Lifted { uid: u, target, .. } if u == uid => {
                    *s.kernel.slots.get_mut(&CHAT_DRAG) = ChatDrag::Dropped { uid: u };
                    tx.animated();
                    tx.wake_after(std::time::Duration::ZERO);
                    if d.cancelled() {
                        return;
                    }
                    let head = target.and_then(|t| s.kernel.slots.untracked(&CHAT_LIVE).heads.borrow().get(&t).and_then(|(_, h)| h.clone()));
                    if let Some((to, project, name)) = head {
                        let to = ServerKey(std::sync::Arc::from(to.as_str()));
                        super::move_chat::start(s, server, id, &to, &project, &name);
                    }
                }
                _ => *s.kernel.slots.get_mut(&CHAT_DRAG) = ChatDrag::Idle,
            }
        }
    }
}
''')
print("ok", NAV + "chat_drag.rs")

edit("mod.rs", "pub(crate) mod pin_drag;\n", "pub(crate) mod pin_drag;\npub(crate) mod chat_drag;\n")
# Every state slot must be registered, or the first read panics ("slot ... is not registered").
edit("mod.rs", """        builder.register_slot(&pin_drag::PIN_LIVE);\n""",
     """        builder.register_slot(&pin_drag::PIN_LIVE);\n        builder.register_slot(&chat_drag::CHAT_DRAG);\n        builder.register_slot(&chat_drag::CHAT_LIVE);\n""")
edit("mod.rs", "            changed |= pin_drag::poll(s);\n", "            changed |= pin_drag::poll(s);\n            changed |= chat_drag::poll(s);\n")

# --- Rows: any unpinned top-level chat drags (pinned rows keep reordering).
R = "row.rs"
edit(R, """    let row_key = format!("nav-row-{}", sr.uid());
    let heard = s.session_browser_heard(&info.server, &info.id);""", """    // Fork (Tornos): other top-level chats drag onto a project to move (`chat_drag`).
    let chat_draggable = !draggable && sr.depth == 0 && !sr.archived && !info.id.as_str().is_empty();
    let (chat_dx, chat_dy, chat_lifted) = if chat_draggable { super::chat_drag::offset(s, sr.uid()) } else { (0.0, 0.0, false) };
    let own_section = match info.project_id.as_deref() {
        Some(pid) => format!("project:{}\\0{pid}", info.server.as_str()),
        None => "project:none".to_owned(),
    };
    let row_key = format!("nav-row-{}", sr.uid());
    let heard = s.session_browser_heard(&info.server, &info.id);""")
edit(R, "            (drag_offset.to_bits(), drag_lifted),",
     "            (drag_offset.to_bits(), drag_lifted, chat_dx.to_bits(), chat_dy.to_bits(), chat_lifted),")
edit(R, """                if draggable && super::pin_drag::take_press(s, &uid_press) {
                    return;
                }""", """                if draggable && super::pin_drag::take_press(s, &uid_press) {
                    return;
                }
                if chat_draggable && super::chat_drag::take_press(s, &uid_press) {
                    return;
                }""")
edit(R, """        let row_el = if draggable { pinned_drag(row_el, sr.uid(), drag_offset, drag_lifted) } else { row_el };""",
     """        let row_el = if draggable { pinned_drag(row_el, sr.uid(), drag_offset, drag_lifted) } else { row_el };
        let row_el = if chat_draggable {
            chat_drag_row(row_el, sr.uid(), &info.server, info.id.as_str(), &own_section, (chat_dx, chat_dy), chat_lifted)
        } else {
            row_el
        };""")
edit(R, """/// A pinned row reorders by dragging (`pin_drag.rs`)""", """/// Fork (Tornos): a chat row drags onto a project (`chat_drag.rs`): it reports where it lays out and
/// follows the pointer while lifted.
fn chat_drag_row(row_el: El, uid: &str, server: &opencode_kit::servers::ServerKey, id: &str, own: &str, offset: (f32, f32), lifted: bool) -> El {
    let (rect_uid, drag_uid, srv, sid, own) = (uid.to_owned(), uid.to_owned(), server.clone(), id.to_owned(), own.to_owned());
    let row_el = row_el
        .on_layout_tx(move |s: &mut App, rect: [f32; 4], tx: &mut Tx| {
            tx.live_only();
            super::chat_drag::note_row(s, &rect_uid, rect);
        })
        .on_drag(move |s: &mut App, d: &mut rune::Drag, tx: &mut Tx| super::chat_drag::on_drag(s, &drag_uid, &srv, &sid, &own, d, tx))
        .offset(offset.0, offset.1);
    if lifted {
        row_el.raise().offset_motion(rune::Anim::INSTANT)
    } else {
        row_el.offset_motion(GLIDE)
    }
}

/// A pinned row reorders by dragging (`pin_drag.rs`)""")

# --- Headers: report where they are (project headers as drop targets) and light up under a drag.
S = "list/section.rs"
edit(S, """        sec.read.len().hash(&mut h);
        for (srv, id) in sec.read.iter() {
            (srv.as_str(), id.as_str()).hash(&mut h);
        }
        h.finish()
    };
    rune::memo(hdr_key.as_str(), hdr_ver, || {""", """        sec.read.len().hash(&mut h);
        for (srv, id) in sec.read.iter() {
            (srv.as_str(), id.as_str()).hash(&mut h);
        }
        drop_hot.hash(&mut h);
        h.finish()
    };
    rune::memo(hdr_key.as_str(), hdr_ver, || {""")
edit(S, """pub(super) fn render_section_header(s: &App, p: &Pal, sec: &Section, options: bool) -> El {
    let hdr_key = format!("nav-sec-hdr-{}", sec.id);""", """pub(super) fn render_section_header(s: &App, p: &Pal, sec: &Section, options: bool) -> El {
    let hdr_key = format!("nav-sec-hdr-{}", sec.id);
    // Fork (Tornos): lit while a dragged chat would land in this project (`chat_drag`).
    let drop_hot = super::super::chat_drag::hot(s, &sec.id);""")
edit(S, """        hdr
    })
}

fn hide_section""", """        // Fork (Tornos): where this header is, for dragging chats onto projects; lit as a target.
        let drop_head = match heading {
            SectionHeading::Project { server: Some(srv), project_id: Some(pid), name, .. } => Some((srv.as_str().to_owned(), pid.clone(), name.clone())),
            _ => None,
        };
        let drop_id = sec.id.clone();
        if drop_hot {
            hdr = hdr.fill(p.pressed).radius(6.0);
        }
        hdr.on_layout_tx(move |s: &mut App, rect: [f32; 4], tx: &mut Tx| {
            tx.live_only();
            super::super::chat_drag::note_head(s, &drop_id, rect, drop_head.clone());
        })
    })
}

fn hide_section""")

# --- New project on the area's server (area ids carry it when servers show: `area:<server>\\0<area>`).
edit(S, """        if let SectionHeading::Area { name } = heading {
            let area = name.clone();
            hdr = hdr.on_secondary_press(move |s: &mut App, press, tx| {
                let area = area.clone();""", """        if let SectionHeading::Area { name } = heading {
            let area = name.clone();
            let area_server = sec.id.strip_prefix("area:").and_then(|r| r.split_once('\\0')).map(|(srv, _)| srv.to_owned());
            hdr = hdr.on_secondary_press(move |s: &mut App, press, tx| {
                let area_server = area_server.clone();
                let area = area.clone();""")
# Fork (Tornos): New project goes on the server the area is under (switching to it when picked).
edit(S, """                    if picked == Some("area:new-project") {
                        super::super::new_project::open(s, &area, tx);""", """                    if picked == Some("area:new-project") {
                        if let Some(srv) = &area_server {
                            let key = ServerKey(std::sync::Arc::from(srv.as_str()));
                            if key != *crate::servers::runtime::active(s) {
                                crate::servers::runtime::switch(s, &key);
                            }
                        }
                        super::super::new_project::open(s, &area, tx);""")


# ---- Guard: every Slot this patch declares is registered (an unregistered slot crashes at first read).
import re, subprocess
src = open(NAV + "chat_drag.rs").read()
crate_src = subprocess.run(["grep", "-rh", "register_slot", "packages/desktop/apps/desktop/src"], capture_output=True, text=True).stdout
for name in re.findall(r"static (\w+): Slot<", src):
    if f"chat_drag::{name})" not in crate_src:
        sys.exit(f"slot {name} is declared but never registered")
print("ok slots registered")
