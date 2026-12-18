#!/usr/bin/env python3
"""Fork patch 0012 generator: right-click a section's header in Recent > Move to > a project.

A section can be given a home: a project (it's drawn inside it in Group by Project, whatever
projects its chats are from), "Top of the list" (it stays at the top), or "Automatic" (patch 0011's
rule: inside the project all its chats share, otherwise at the top). Saved on the section in the
sidebar's sections doc as "home": "<server>\\0<project id>", "" (top), or absent (automatic).
Run from the upstream checkout root after 0001-0011. Anchors must match exactly once (edit_n: n times).
"""
import sys

S = "packages/desktop/apps/desktop/src/shell/"


def edit(path, old, new, n=1):
    p = S + path
    s = open(p).read()
    if s.count(old) != n:
        sys.exit(f"{p}: anchor found {s.count(old)} times, expected {n}:\n{old[:200]}")
    open(p, "w").write(s.replace(old, new))
    print("ok", p)


# --- The saved section: an optional home.
edit("tabs/sections/model.rs", """    pub collapsed: bool,
    pub members: Vec<String>,
}

/// Every section of a window, top to bottom.""", """    pub collapsed: bool,
    pub members: Vec<String>,
    /// Fork: where Recent draws it in Group by Project: `<server>\\0<project id>`, `""` for the top
    /// of the list, `None` for automatic (inside the project all its chats share).
    pub home: Option<String>,
}

/// Every section of a window, top to bottom.""")
edit("tabs/sections/model.rs", """                        Some(Section { id, name, collapsed: s["collapsed"].as_bool().unwrap_or(false), members })""",
     """                        let home = s["home"].as_str().map(str::to_owned);
                        Some(Section { id, name, collapsed: s["collapsed"].as_bool().unwrap_or(false), members, home })""")
edit("tabs/sections/model.rs", """json!({ "id": s.id, "name": s.name, "collapsed": s.collapsed, "tabs": s.members })""",
     """json!({ "id": s.id, "name": s.name, "collapsed": s.collapsed, "tabs": s.members, "home": s.home })""")
edit("tabs/sections/old_groups.rs", "name: name.to_owned(), collapsed: false, members })",
     "name: name.to_owned(), collapsed: false, members, home: None })")
edit("tabs/sections/sessions.rs", "collapsed: false, members: vec![uid.to_owned()] };",
     "collapsed: false, members: vec![uid.to_owned()], home: None };")
edit("tabs/sections/ops.rs", "collapsed: false, members: Vec::new() };",
     "collapsed: false, members: Vec::new(), home: None };")
edit("tabs/sections/ops.rs", """                collapsed: group.collapsed && !activate,
                members: vec![uid_owned.clone()],
            });""", """                collapsed: group.collapsed && !activate,
                members: vec![uid_owned.clone()],
                home: None,
            });""")
edit("tabs/sections/sessions.rs", """/// Session `uid` out of its section.""", """/// Fork: section `id`'s home in Recent (see `Section::home`).
pub fn set_home(s: &mut App, id: &str, home: Option<String>) {
    if state(s).doc.get(id).is_none_or(|x| x.home == home) {
        return;
    }
    update(s, |d| {
        if let Some(sec) = d.get_mut(id) {
            sec.home = home;
        }
    });
}

/// Session `uid` out of its section.""")

# --- To the navigation list.
edit("navigation/model.rs", """pub struct UserSection {
    pub id: String,
    pub name: String,
    pub members: Vec<String>,
}""", """pub struct UserSection {
    pub id: String,
    pub name: String,
    pub members: Vec<String>,
    /// Fork: see `tabs::sections::Section::home`.
    pub home: Option<String>,
}""")
edit("navigation/source.rs", ".map(|x| UserSection { id: x.id.clone(), name: x.name.clone(), members: x.members.clone() })",
     ".map(|x| UserSection { id: x.id.clone(), name: x.name.clone(), members: x.members.clone(), home: x.home.clone() })")

N = "navigation/view_model.rs"
edit(N, "FxHashMap<(String, String), (usize, Vec<(String, String, Vec<usize>)>)>",
     "FxHashMap<(String, String), (Option<usize>, Vec<(String, String, Vec<usize>)>)>", n=2)
edit(N, """            let home = if matches!(group_by, GroupBy::Project) {
                let mut keys = list.iter().map(|&i| {""", """            let home = if !matches!(group_by, GroupBy::Project) || u.home.as_deref() == Some("") {
                None
            } else if let Some((srv, pid)) = u.home.as_deref().and_then(|h| h.split_once('\\0')) {
                Some(((srv.to_owned(), pid.to_owned()), list.first().copied()))
            } else {
                let mut keys = list.iter().map(|&i| {""")
edit(N, """                    Some(Some(first)) if keys.all(|k| k == Some(first)) => Some(((first.0.to_owned(), first.1.to_owned()), list[0])),
                    _ => None,
                }
            } else {
                None
            };""", """                    Some(Some(first)) if keys.all(|k| k == Some(first)) => Some(((first.0.to_owned(), first.1.to_owned()), Some(list[0]))),
                    _ => None,
                }
            };""")
edit(N, """            for (rep, _) in user_under.values() {
                let s = &input.sessions[*rep];
                let pid = s.project_id.as_deref();
                buckets.entry(pid.map(|pid| (s.server.as_str(), pid))).or_insert_with(|| new_bucket(s.as_ref(), pid));
            }""", """            for ((srv, pid), (rep, _)) in &user_under {
                if let Some(p) = input.projects.iter().find(|p| p.server.as_str() == srv.as_str() && &*p.id == pid.as_str()) {
                    buckets.entry(Some((p.server.as_str(), &*p.id))).or_insert_with(|| ProjectBucket {
                        rank: 0,
                        server: Some(p.server.clone()),
                        project_id: Some(pid.clone()),
                        name: p.name.to_string(),
                        list: Vec::new(),
                        shelf: None,
                    });
                } else if let Some(rep) = rep {
                    let s = &input.sessions[*rep];
                    if s.server.as_str() == srv.as_str() && s.project_id.as_deref() == Some(pid.as_str()) {
                        let pid = s.project_id.as_deref();
                        buckets.entry(pid.map(|pid| (s.server.as_str(), pid))).or_insert_with(|| new_bucket(s.as_ref(), pid));
                    }
                }
            }""")

# --- The header's right-click menu: Move to > Automatic / Top of the list / projects.
edit("view/sidebar/sections/menu.rs", """        .item(Item::new("toggle", if collapsed { t!("rune.sections.expand") } else { t!("rune.sections.collapse") }))
        .item(Item::new("remove", t!("rune.sections.remove")));
    tx.instant();
    let id = id.to_owned();
    popup::open(s, menu, at, tx, move |s: &mut App, picked, tx| {
        tx.instant();
        match picked {
            Some("rename") => sec::start_rename(s, &id, tx),
            Some("toggle") => sec::sessions::fold(s, &id),
            Some("remove") => sec::remove_section(s, &id, tx),
            _ => {}
        }
    });""", """        .item(Item::new("toggle", if collapsed { t!("rune.sections.expand") } else { t!("rune.sections.collapse") }));
    // Fork: Move to > where Recent draws it (Group by Project): automatic, the top, or a project.
    let (input, _) = crate::shell::navigation::cached_view(s);
    let mut projects: Vec<(String, String, String)> = input
        .projects
        .iter()
        .map(|p| {
            let server = input.servers.iter().find(|x| x.key == p.server).map_or_else(|| p.server.as_str().to_owned(), |x| x.name.clone());
            (format!("{}\\0{}", p.server.as_str(), p.id), p.name.to_string(), server)
        })
        .collect();
    projects.sort_by(|a, b| rune::text::compare_names(&a.1, &b.1).then_with(|| a.2.cmp(&b.2)));
    projects.dedup_by(|a, b| a.0 == b.0);
    let many = input.servers.len() > 1;
    let mut to = Menu::new(t!("rune.sections.moveTo"))
        .min_width(200.0)
        .item(Item::new("home:auto", "Automatic (where its chats are)").radio(section.home.is_none()))
        .item(Item::new("home:top", "Top of the list").radio(section.home.as_deref() == Some("")))
        .separator();
    for (i, (key, name, server)) in projects.iter().enumerate() {
        let mut item = Item::new(format!("home:p:{i}"), name.clone()).radio(section.home.as_deref() == Some(key.as_str()));
        if many {
            item = item.hint(server.clone());
        }
        to = to.item(item);
    }
    let menu = menu.submenu("home", "Move to", to).separator().item(Item::new("remove", t!("rune.sections.remove")));
    tx.instant();
    let id = id.to_owned();
    popup::open(s, menu, at, tx, move |s: &mut App, picked, tx| {
        tx.instant();
        match picked {
            Some("rename") => sec::start_rename(s, &id, tx),
            Some("toggle") => sec::sessions::fold(s, &id),
            Some("remove") => sec::remove_section(s, &id, tx),
            Some("home:auto") => sec::sessions::set_home(s, &id, None),
            Some("home:top") => sec::sessions::set_home(s, &id, Some(String::new())),
            Some(p) if p.starts_with("home:p:") => {
                if let Some((key, _, _)) = p["home:p:".len()..].parse::<usize>().ok().and_then(|i| projects.get(i)) {
                    sec::sessions::set_home(s, &id, Some(key.clone()));
                }
            }
            _ => {}
        }
    });""")

# Other places that build a section (side tabs' old groups, the design scenes).
edit("tabs/sections/model.rs", "collapsed: g.folded.contains(id), members }));", "collapsed: g.folded.contains(id), members, home: None }));")
edit("view/sidebar/sections/story.rs", 'name: "Lumen".into(), collapsed: false, members: lumen }];', 'name: "Lumen".into(), collapsed: false, members: lumen, home: None }];')
edit("view/sidebar/sections/look.rs", 'name: "Lumen".into(), collapsed: false, members: lumen },', 'name: "Lumen".into(), collapsed: false, members: lumen, home: None },')
edit("view/sidebar/sections/look.rs", 'name: "Harbor".into(), collapsed: false, members: harbor },', 'name: "Harbor".into(), collapsed: false, members: harbor, home: None },')
