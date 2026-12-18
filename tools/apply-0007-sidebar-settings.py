#!/usr/bin/env python3
"""Fork patch 0007 generator: a Settings button in the sidebar, right under Home (Sidebar layout).

Same icon, label and action as the Home page's own Settings row (shell/view/home/projects.rs);
it's highlighted while Settings is open, and a second click closes Settings.
Run from the upstream checkout root after 0001-0006. Anchors must match exactly once.
"""
import sys

F = "packages/desktop/apps/desktop/src/shell/navigation/list.rs"


def edit(old, new):
    s = open(F).read()
    if s.count(old) != 1:
        sys.exit(f"{F}: anchor not found exactly once:\n{old[:200]}")
    open(F, "w").write(s.replace(old, new))
    print("ok", F)


edit("""    let home_active = s.home_shown();
    let actions_ver = (
        (p.theme, p.generation, p.dark, p.forced, p.readable, opencode_ui::readability::stamp()),
        opencode_i18n::locale().id(),
        home_active,
        auto_active,
    );""",
     """    let home_active = s.home_shown();
    // Fork (Tornos): Settings sits in the sidebar, under Home.
    let settings_active = s.settings_open();
    let actions_ver = (
        (p.theme, p.generation, p.dark, p.forced, p.readable, opencode_ui::readability::stamp()),
        opencode_i18n::locale().id(),
        home_active,
        auto_active,
        settings_active,
    );""")
edit("""        let search = action_btn(p, "nav-search", &ic::MAGNIFYING_GLASS, t!("command.session.search"), false);""",
     """        let settings_btn = action_btn(p, "nav-settings", &ic::SETTINGS_GEAR, t!("sidebar.settings"), settings_active);
        let search = action_btn(p, "nav-search", &ic::MAGNIFYING_GLASS, t!("command.session.search"), false);""")
edit("""            .child(home.on_press(|s: &mut App, tx: &mut Tx| {
                s.toggle_home(tx);
            }))""",
     """            .child(home.on_press(|s: &mut App, tx: &mut Tx| {
                s.toggle_home(tx);
            }))
            .child(settings_btn.on_press(|s: &mut App, tx: &mut Tx| s.toggle_settings(tx)))""")
