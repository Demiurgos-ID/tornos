#!/usr/bin/env python3
"""Fork patch 0004 generator: "Move to area" on a project header's right-click menu.

Run from the upstream checkout root after 0001-0003. Anchors must match exactly once.
Moving = renaming the project `Area › Name` via the app's own RenameProject job (server
PATCH /api/project/{id}); the project's folder never moves, so sessions stay attached.
"""
import sys

F = "packages/desktop/apps/desktop/src/shell/navigation/list/section.rs"


def edit(old, new, count=1):
    s = open(F).read()
    n = s.count(old)
    if n != count:
        sys.exit(f"{F}: expected {count} match(es), found {n} for:\n{old[:160]}")
    open(F, "w").write(s.replace(old, new))
    print("ok", F)


# 1) Build the area submenu when the menu opens (needs `s`), use it in the project branch.
edit("""            hdr = hdr.on_secondary_press(move |s: &mut App, press, tx| {
                let mut has_base = false;
                let mut menu = if projectless {
                    has_base = true;
                    Menu::new(t!("navigation.section.noProject")).item(Item::new("new", t!("command.session.new")))
                } else if project_id.is_some() {
                    has_base = true;
                    Menu::new(t!("common.moreOptions"))
                        .item(Item::new("edit", t!("dialog.project.edit.title")))
                        .separator()""",
     """            hdr = hdr.on_secondary_press(move |s: &mut App, press, tx| {
                let mut has_base = false;
                // Fork: Move to area ▸ for a project's header.
                let area_menu = project_id.as_deref().map(|pid| move_to_area_menu(s, &server, pid));
                let mut menu = if projectless {
                    has_base = true;
                    Menu::new(t!("navigation.section.noProject")).item(Item::new("new", t!("command.session.new")))
                } else if let Some(area_menu) = area_menu {
                    has_base = true;
                    Menu::new(t!("common.moreOptions"))
                        .item(Item::new("edit", t!("dialog.project.edit.title")))
                        .submenu("area:move", MOVE_TO_AREA, area_menu)
                        .separator()""")

# 2) Handle the picks.
edit("""                        hide if hide.starts_with("hide:") => hide_section(s, unread.iter().chain(read.iter()), hide, tx),""",
     """                        "area:none" => {
                            if let Some(id) = &pid {
                                move_project_to_area(s, &srv, id, None);
                            }
                        }
                        "area:new" => {
                            if let Some(id) = &pid {
                                s.open_project_settings(&srv, id, tx);
                            }
                        }
                        to if to.starts_with(AREA_PICK) => {
                            if let Some(id) = &pid {
                                move_project_to_area(s, &srv, id, Some(&to[AREA_PICK.len()..]));
                            }
                        }
                        hide if hide.starts_with("hide:") => hide_section(s, unread.iter().chain(read.iter()), hide, tx),""")

# 3) Helpers at the end of the file.
s = open(F).read().rstrip("\n")
s += '''

const MOVE_TO_AREA: &str = "Move to area";
const AREA_PICK: &str = "area:to:";

/// Fork: project `pid`'s full name on `server` (`Area › Name` or just `Name`).
fn project_full_name(s: &App, server: &ServerKey, pid: &str) -> Option<String> {
    let (input, _) = super::super::cached_view(s);
    input.projects.iter().find(|p| &p.server == server && &*p.id == pid).map(|p| p.name.to_string())
}

/// Fork: Move to area ▸ — every area a project uses, the current one
/// checked, then No area and New area… (which opens the project's settings to type the name).
fn move_to_area_menu(s: &App, server: &ServerKey, pid: &str) -> Menu {
    let (input, _) = super::super::cached_view(s);
    let current = project_full_name(s, server, pid).unwrap_or_default();
    let here = super::super::model::split_area(&current).map(|(a, _)| a.to_owned());
    let mut areas: Vec<String> = Vec::new();
    for p in input.projects.iter() {
        if let Some((a, _)) = super::super::model::split_area(&p.name)
            && !areas.iter().any(|x| x.eq_ignore_ascii_case(a))
        {
            areas.push(a.to_owned());
        }
    }
    areas.sort_by(|a, b| rune::text::compare_names(a, b));
    let mut menu = Menu::new(MOVE_TO_AREA);
    for a in areas {
        let on = here.as_deref().is_some_and(|h| h.eq_ignore_ascii_case(&a));
        menu = menu.item(Item::new(format!("{AREA_PICK}{a}"), a.clone()).radio(on));
    }
    menu.separator().item(Item::new("area:none", "No area").radio(here.is_none())).item(Item::new("area:new", "New area\\u{2026}"))
}

/// Fork: renames project `pid` to `Area › Name` (or back to `Name`), keeping its own name.
/// Only the name changes; the folder and its sessions stay where they are.
fn move_project_to_area(s: &mut App, server: &ServerKey, pid: &str, area: Option<&str>) {
    let Some(current) = project_full_name(s, server, pid) else { return };
    let own = super::super::model::split_area(&current).map_or(current.as_str(), |(_, p)| p).to_owned();
    let name = match area {
        Some(a) => format!("{a} \\u{203a} {own}"),
        None => own,
    };
    if name == current {
        return;
    }
    <App as opencode_feature_settings::SettingsHost>::spawn_job(
        s,
        opencode_feature_settings::SettingsJob::ForServer {
            server: server.clone(),
            request: opencode_feature_settings::SettingsRequest::RenameProject { server: server.clone(), id: pid.to_owned(), name },
        },
    );
}
'''
open(F, "w").write(s)
print("ok", F, "(helpers)")
