#!/usr/bin/env python3
"""Fork patch 0014 generator: move a chat to another project (folder), on this or another server;
and New session from a project's right-click menu.

A chat is tied to its folder on its server, so moving it re-creates it there: export it (and its
subagent chats), import it at the target project's folder keeping its ids (on the same server via a
temporary copy with new ids, so a full copy exists at every step), then delete the original. The
moved chat gets a standing instruction saying where it came from and where old paths point.
Sections follow it. A running chat isn't moved.
Recent sidebar: right-click a chat > Move to project > (projects, with their server when there are
several). Right-click a project's header > New session (a new chat in its folder, on its server).
Run from the upstream checkout root after 0001-0013. Anchors must match exactly once.
"""
import sys

D = "packages/desktop/"
NAV = D + "apps/desktop/src/shell/navigation/"


def edit(path, old, new):
    s = open(path).read()
    if s.count(old) != 1:
        sys.exit(f"{path}: anchor found {s.count(old)} times, expected 1:\n{old[:200]}")
    open(path, "w").write(s.replace(old, new))
    print("ok", path)


# ---- opencode-kit: a write with a longer timeout (importing a long chat can take a while).
edit(D + "crates/opencode-kit/src/client.rs", """    pub async fn write(&self, method: &'static str, path: &str, body: Option<Value>) -> Result<Value, WireError> {""",
     """    /// Fork (Tornos): [`Self::write`] allowing `secs` seconds (moving a long chat).
    pub async fn write_long(&self, method: &'static str, path: &str, body: Option<Value>, secs: u64) -> Result<Value, WireError> {
        self.write_within(method, path, body, Duration::from_secs(secs)).await
    }

    pub async fn write(&self, method: &'static str, path: &str, body: Option<Value>) -> Result<Value, WireError> {""")

# ---- The move itself.
open(NAV + "move_chat.rs", "w").write(r'''//! Fork (Tornos): move a chat to another project's folder, on its server or another (export, import
//! there keeping its ids, delete the original); and New session in a project.

use opencode_kit::servers::ServerKey;
use rune::Tx;
use serde_json::{Map, Value, json};

use crate::App;
use crate::popup::{Item, Menu};

/// Item ids of Move to project's entries.
pub const PICK: &str = "mv:";

/// Move to project: every project but the chat's own, with its server when there are several.
/// The targets are by index (`mv:<i>`).
pub fn menu(s: &App, server: &ServerKey, id: &str) -> (Menu, Vec<(ServerKey, String, String)>) {
    let (input, _) = super::cached_view(s);
    let own = input.sessions.iter().find(|x| x.server == *server && x.id.as_str() == id).and_then(|x| x.project_id.as_deref().map(str::to_owned));
    let many = input.servers.len() > 1;
    let pos = |k: &ServerKey| input.servers.iter().position(|x| x.key == *k).unwrap_or(usize::MAX);
    let mut list: Vec<(usize, ServerKey, String, String, String)> = input
        .projects
        .iter()
        .filter(|p| !(p.server == *server && own.as_deref() == Some(&*p.id)))
        .map(|p| {
            let srv = input.servers.iter().find(|x| x.key == p.server).map_or_else(|| p.server.as_str().to_owned(), |x| x.name.clone());
            (pos(&p.server), p.server.clone(), p.id.to_string(), p.name.to_string(), srv)
        })
        .collect();
    list.sort_by(|a, b| a.0.cmp(&b.0).then_with(|| rune::text::compare_names(&a.3, &b.3)));
    list.dedup_by(|a, b| a.1 == b.1 && a.2 == b.2);
    let mut m = Menu::new("Move to project").min_width(220.0).rows_before_scroll(14.0);
    let mut last: Option<usize> = None;
    let mut targets = Vec::with_capacity(list.len());
    for (i, (p, key, pid, name, srv)) in list.into_iter().enumerate() {
        if many && last != Some(p) {
            m = m.group(srv.clone());
            last = Some(p);
        }
        m = m.item(Item::new(format!("{PICK}{i}"), name.clone()));
        targets.push((key, pid, name));
    }
    (m, targets)
}

/// Starts moving chat `id` on `from` to project `project` on `to` (`name` for the toast).
pub fn start(s: &mut App, from: &ServerKey, id: &str, to: &ServerKey, project: &str, name: &str) {
    let src = crate::servers::runtime::live_server_for_key(s, from);
    let dst = crate::servers::runtime::live_server_for_key(s, to);
    let (Some(src), Some(dst)) = (src, dst) else {
        crate::status_toast::fail(s, "Couldn't move the chat", "Its server or the target server isn't connected.");
        return;
    };
    let label = |k: &ServerKey| {
        let (input, _) = super::cached_view(s);
        input.servers.iter().find(|x| x.key == *k).map_or_else(|| k.as_str().to_owned(), |x| x.name.clone())
    };
    let names = (label(from), label(to));
    let was_open = matches!(&*s.route, crate::Route::Session { server, id: open } if server == from && open == id);
    crate::status_toast::succeed(s, format!("Moving the chat to {name}\u{2026}"), "");
    let same = from == to;
    let (from, to, id, project, name) = (from.clone(), to.clone(), id.to_owned(), project.to_owned(), name.to_owned());
    s.job_async(move |_| async move {
        let result = run(&src, &dst, same, &id, &project, &names).await;
        Box::new(move |s: &mut App, tx: &mut Tx| match result {
            Ok((new_id, warning)) => {
                // Its section, if any, follows it (its uid changes with its server or a new id).
                let (old_uid, new_uid) = (crate::tabs::session_uid(&from, &id), crate::tabs::session_uid(&to, &new_id));
                if old_uid != new_uid && crate::tabs::sections::state(s).doc.section_of(&old_uid).is_some() {
                    crate::tabs::sections::update(s, |d| {
                        for sec in &mut d.sections {
                            for m in &mut sec.members {
                                if *m == old_uid {
                                    m.clone_from(&new_uid);
                                }
                            }
                        }
                    });
                }
                match warning {
                    Some(w) => crate::status_toast::fail(s, format!("Moved to {name}, with a catch"), w),
                    None => crate::status_toast::succeed(s, format!("Moved to {name}"), ""),
                }
                if was_open {
                    crate::surfaces::automations::open_session(s, &to, &new_id, tx);
                }
            }
            Err(why) => crate::status_toast::fail(s, "Couldn't move the chat", why),
        }) as crate::jobs::Apply
    });
}

fn unwrap(v: Value) -> Value {
    match v {
        Value::Object(mut m) if m.contains_key("data") && !m.contains_key("info") => m.remove("data").unwrap_or(Value::Null),
        other => other,
    }
}

/// A new id like `old`: its prefix and time part kept, its random tail new.
fn renew(old: &str) -> String {
    const ALPHA: &[u8] = b"0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz";
    let Some((pre, body)) = old.split_once('_') else { return old.to_owned() };
    let keep = body.len().min(12);
    let mut raw = vec![0u8; body.len() - keep];
    if getrandom::fill(&mut raw).is_err() {
        return old.to_owned();
    }
    let tail: String = raw.iter().map(|b| ALPHA[usize::from(*b) % ALPHA.len()] as char).collect();
    format!("{pre}_{}{tail}", &body[..keep])
}

fn is_id(v: &str) -> bool {
    let Some((pre, body)) = v.split_once('_') else { return false };
    matches!(pre, "ses" | "msg") && (20..=30).contains(&body.len()) && body.bytes().all(|b| b.is_ascii_alphanumeric())
}

/// Every chat and message id in `v` (whole strings only) to its new one, the same old id always
/// to the same new id.
fn remap(v: &mut Value, ids: &mut std::collections::HashMap<String, String>) {
    match v {
        Value::String(x) if is_id(x) => {
            let new = ids.entry(x.clone()).or_insert_with(|| renew(x)).clone();
            *x = new;
        }
        Value::Array(a) => a.iter_mut().for_each(|x| remap(x, ids)),
        Value::Object(o) => o.values_mut().for_each(|x| remap(x, ids)),
        _ => {}
    }
}

/// Imports `copies` (parents first) on `dst`.
async fn import_all(dst: &opencode_kit::client::Server, copies: &[Value]) -> Result<(), String> {
    for copy in copies {
        dst.write_long("POST", "/api/experimental/session/import", Some(copy.clone()), 180).await.map_err(|e| e.to_string())?;
    }
    Ok(())
}

/// Moves chat `id` (and its subagent chats) from `src` to project `project` on `dst`, keeping its
/// ids when it can: on another server it's imported as it is; on the same one a temporary copy
/// with new ids is imported first, then the original is deleted, re-imported with its own ids
/// in the new folder, and the temporary copy deleted. At every step a full copy exists. Returns
/// the chat's id after the move and a warning when it ended up with new ids.
async fn run(
    src: &opencode_kit::client::Server,
    dst: &opencode_kit::client::Server,
    same: bool,
    id: &str,
    project: &str,
    names: &(String, String),
) -> Result<(String, Option<String>), String> {
    let folder = dst
        .projects()
        .await
        .map_err(|e| format!("listing the target's projects: {e}"))?
        .into_iter()
        .find(|p| p.id == project)
        .map(|p| p.directory)
        .ok_or("the target project isn't on its server any more")?;
    // The chat, then its subagent chats, parents before children (import needs parents first).
    let mut order = vec![id.to_owned()];
    let mut i = 0;
    while i < order.len() && order.len() < 200 {
        let kids = src.children(&order[i]).await.map_err(|e| format!("listing its subagent chats: {e}"))?;
        order.extend(kids.into_iter().map(|k| k.id.as_str().to_owned()));
        i += 1;
    }
    let mut old_folder = String::new();
    let mut originals = Vec::with_capacity(order.len());
    for (n, sid) in order.iter().enumerate() {
        let mut v = unwrap(src.get(&format!("/api/experimental/session/{sid}/export")).await.map_err(|e| format!("exporting it: {e}"))?);
        let Some(Value::Object(mut info)) = v.get_mut("info").map(Value::take) else { return Err("the export had no chat in it".into()) };
        if n == 0 {
            let t = info.get("time");
            let busy = t.and_then(|t| t.get("busy")).and_then(Value::as_i64).unwrap_or(0);
            let idle = t.and_then(|t| t.get("idle")).and_then(Value::as_i64).unwrap_or(0);
            if busy > idle {
                return Err("it's still running; move it when it's done".into());
            }
            // A subagent chat moved on its own leaves its parent behind.
            info.remove("parentID");
            old_folder = info.get("location").and_then(|l| l.get("directory")).and_then(Value::as_str).unwrap_or_default().to_owned();
        }
        // The server needs the chat's own location too: the target folder.
        info.insert("location".into(), json!({ "directory": folder }));
        let messages = v.get_mut("messages").map(Value::take).unwrap_or_else(|| json!([]));
        let mut copy = Map::new();
        copy.insert("info".into(), Value::Object(info));
        copy.insert("messages".into(), messages);
        copy.insert("location".into(), json!({ "directory": folder }));
        originals.push(Value::Object(copy));
    }
    let renewed = |ids: &mut std::collections::HashMap<String, String>| -> Vec<Value> {
        originals
            .iter()
            .map(|c| {
                let mut c = c.clone();
                let keep = c["location"].take();
                remap(&mut c, ids);
                c["location"] = keep;
                c
            })
            .collect()
    };
    let (final_id, warning) = if !same {
        // Another server: as it is; new ids only if they're taken there (it was moved back).
        match import_all(dst, &originals).await {
            Ok(()) => (id.to_owned(), None),
            Err(_) => {
                let mut ids = std::collections::HashMap::new();
                import_all(dst, &renewed(&mut ids)).await.map_err(|e| format!("importing it: {e}"))?;
                (ids.get(id).cloned().ok_or("the copy got no id")?, Some("Its id was taken on that server, so it got a new one.".to_owned()))
            }
        }
    } else {
        let mut ids = std::collections::HashMap::new();
        let temp = renewed(&mut ids);
        let temp_id = ids.get(id).cloned().ok_or("the copy got no id")?;
        import_all(dst, &temp).await.map_err(|e| format!("importing it: {e}"))?;
        dst.get(&format!("/api/session/{temp_id}")).await.map_err(|e| format!("checking the copy: {e}"))?;
        src.delete_session(id).await.map_err(|e| format!("the copy is in place, but removing the original failed: {e}"))?;
        match import_all(dst, &originals).await {
            Ok(()) => {
                // Best effort: the temporary copy (and its subagent chats) goes.
                let _ = dst.delete_session(&temp_id).await;
                (id.to_owned(), None)
            }
            Err(e) => (temp_id, Some(format!("It's moved, but with a new id (links to the old one won't find it): {e}"))),
        }
    };
    if same {
        // The original is gone already.
    } else {
        src.delete_session(id).await.map_err(|e| format!("it's in place on {}, but removing the original failed: {e}", names.1))?;
    }
    // A standing note, so the AI knows where the paths in its history point.
    let note = if same {
        format!(
            "This chat was moved from the folder {old_folder} to {folder} (both on the server {}). Paths in earlier messages refer to {old_folder}; \
             the files there were not moved. Work in {folder} from now on unless asked otherwise.",
            names.0
        )
    } else {
        format!(
            "This chat was moved from the server {} (folder {old_folder}) to the server {} (folder {folder}). Paths in earlier messages refer to \
             {old_folder} on {}; those files were not moved and aren't reachable from here. Work in {folder} on this server from now on.",
            names.0, names.1, names.0
        )
    };
    let _ = dst
        .write("PUT", &format!("/api/experimental/session/{final_id}/instructions/entries/tornos-moved"), Some(json!({ "value": note })))
        .await;
    Ok((final_id, warning))
}

/// A new chat in project `project`'s folder on `server` (switching the window to that server).
pub fn new_session(s: &mut App, server: &ServerKey, project: &str, tx: &mut Tx) {
    if *server != *crate::servers::runtime::active(s) {
        crate::servers::runtime::switch(s, server);
    }
    let dir = s.projects.iter().find(|p| p.id == project).map(|p| p.directory.clone());
    match dir {
        Some(dir) => s.new_session_in(&dir, tx),
        None => crate::status_toast::fail(s, "Couldn't start a chat there", "The project isn't loaded yet; try again in a moment."),
    }
}
''')
print("ok", NAV + "move_chat.rs")

edit(NAV + "mod.rs", "pub mod new_project;\n", "pub mod new_project;\npub mod move_chat;\n")

# ---- Recent row menu: Move to project.
R = NAV + "row_actions.rs"
edit(R, """    if !pinned && !archived && !id.is_empty() {
        menu = menu.submenu("sec:add", t!("rune.sections.addTo"), crate::view::sidebar::sections::session_add_to(s, uid));
    }""", """    if !pinned && !archived && !id.is_empty() {
        menu = menu.submenu("sec:add", t!("rune.sections.addTo"), crate::view::sidebar::sections::session_add_to(s, uid));
    }
    // Fork (Tornos): Move to project ▸ (re-created there with its ids; the original removed).
    let (move_menu, move_targets) = super::move_chat::menu(s, server, id);
    if !archived && !id.is_empty() && !move_targets.is_empty() {
        menu = menu.submenu("mv", "Move to project", move_menu);
    }""")
edit(R, """            section if section.starts_with("sec:") && crate::view::sidebar::sections::run_session_menu(s, &suid, section, tx) => {}""",
     """            section if section.starts_with("sec:") && crate::view::sidebar::sections::run_session_menu(s, &suid, section, tx) => {}
            mv if mv.starts_with(super::move_chat::PICK) => {
                if let Some((to, project, name)) = mv[super::move_chat::PICK.len()..].parse::<usize>().ok().and_then(|i| move_targets.get(i)) {
                    super::move_chat::start(s, &srv, &sid, to, project, name);
                }
            }""")

# ---- Project header menu: New session.
S = NAV + "list/section.rs"
edit(S, """                    Menu::new(t!("common.moreOptions"))
                        .item(Item::new("edit", t!("dialog.project.edit.title")))
                        .submenu("area:move", MOVE_TO_AREA, area_menu)""", """                    Menu::new(t!("common.moreOptions"))
                        .item(Item::new("new-session", t!("command.session.new")))
                        .separator()
                        .item(Item::new("edit", t!("dialog.project.edit.title")))
                        .submenu("area:move", MOVE_TO_AREA, area_menu)""")
edit(S, """                        "new" => s.start_scratch(crate::start_location::Scratch::New, tx),""",
     """                        "new" => s.start_scratch(crate::start_location::Scratch::New, tx),
                        "new-session" => {
                            if let Some(id) = &pid {
                                super::super::move_chat::new_session(s, &srv, id, tx);
                            }
                        }""")
