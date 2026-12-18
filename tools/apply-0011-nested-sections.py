#!/usr/bin/env python3
"""Fork patch 0011 generator: Server > Area > Project > Section nesting in Recent (Group by Project).

- A person's own section (Add to section > New section) whose sessions all belong to one project
  is drawn inside that project, one level deeper, instead of at the top of the list. A section
  with sessions from several projects (or none) stays at the top, as upstream draws it.
- With more than one server, each server's areas and projects sit under a foldable Server header.
- Nesting is a depth (0-3) instead of patch 0003's on/off flag: each level indents 12 pt.
- Folding a parent folds everything under it into the parent (it keeps the selected row, counts
  the rest and carries their marks, as any fold does).
Run from the upstream checkout root after 0001-0010. Anchors must match exactly once.
"""
import sys

N = "packages/desktop/apps/desktop/src/shell/navigation/"


def edit(path, old, new):
    p = N + path
    s = open(p).read()
    if s.count(old) != 1:
        sys.exit(f"{p}: anchor not found exactly once:\n{old[:200]}")
    open(p, "w").write(s.replace(old, new))
    print("ok", p)


def replace_between(path, start, end, new):
    p = N + path
    s = open(p).read()
    if s.count(start) != 1 or s.count(end) != 1:
        sys.exit(f"{p}: block anchors not found exactly once: {start[:80]!r} / {end[:80]!r}")
    a, b = s.index(start), s.index(end)
    if b <= a:
        sys.exit(f"{p}: block anchors out of order")
    open(p, "w").write(s[:a] + new + s[b:])
    print("ok", p, "(block)")


# --- model.rs: depth instead of nested.
edit("model.rs", """    /// Fork: a project section drawn inside its Area (indented, closer to its siblings).
    pub nested: bool,""", """    /// Fork: how deep it's drawn in Server > Area > Project > Section (0 = top; each level indents).
    pub depth: u8,""")

# --- view_model/sections.rs: carry the depth.
edit("view_model/sections.rs", "running, nested: item.nested }", "running, depth: item.depth }")

# --- view_model.rs: Spec gets depth + keep.
edit("view_model.rs", """    entries: SpecEntries,
    nested: bool,
}""", """    entries: SpecEntries,
    /// Fork: nesting depth (Server > Area > Project > Section).
    depth: u8,
    /// Fork: a parent header that stays though it holds no rows itself (its children do).
    keep: bool,
}""")
edit("view_model.rs", "entries: SpecEntries::Sessions(entries), nested: false }",
     "entries: SpecEntries::Sessions(entries), depth: 0, keep: false }")
edit("view_model.rs", "entries: SpecEntries::Drafts(draft_rows), nested: false },",
     "entries: SpecEntries::Drafts(draft_rows), depth: 0, keep: false },")

# User sections: in Group by Project, one whose sessions share one project waits for that project.
edit("view_model.rs", """        for (u, list) in input.user_sections.iter().zip(lists) {
            let heading = SectionHeading::User { id: u.id.clone(), name: u.name.clone() };
            specs.push(Spec::sessions(crate::tabs::sections::sessions::list_id(&u.id), SectionKind::User, Some(heading), build_entries(list, &cmp_recent)));
        }
    }

    match settings.group_by.effective(input.servers.len()) {""", """        for (u, list) in input.user_sections.iter().zip(lists) {
            // Fork: in Group by Project, a section whose sessions all share one project nests in it.
            let home = if matches!(group_by, GroupBy::Project) {
                let mut keys = list.iter().map(|&i| {
                    let s = &input.sessions[i];
                    s.project_id.as_deref().map(|p| (s.server.as_str(), p))
                });
                match keys.next() {
                    Some(Some(first)) if keys.all(|k| k == Some(first)) => Some(((first.0.to_owned(), first.1.to_owned()), list[0])),
                    _ => None,
                }
            } else {
                None
            };
            if let Some((key, rep)) = home {
                user_under.entry(key).or_insert_with(|| (rep, Vec::new())).1.push((u.id.clone(), u.name.clone(), list));
                continue;
            }
            let heading = SectionHeading::User { id: u.id.clone(), name: u.name.clone() };
            specs.push(Spec::sessions(crate::tabs::sections::sessions::list_id(&u.id), SectionKind::User, Some(heading), build_entries(list, &cmp_recent)));
        }
    }

    match group_by {""")
edit("view_model.rs", """    // A person's own sections sit right under the pins, above the automatic ones; a session in one
    // shows only there.
    if !input.user_sections.is_empty() {""", """    let group_by = settings.group_by.effective(input.servers.len());
    // Fork: sections waiting for their project, by (server, project id): a session of it (for the
    // project's name) and each section's (id, name, sessions).
    let mut user_under: FxHashMap<(String, String), (usize, Vec<(String, String, Vec<usize>)>)> = FxHashMap::default();
    // A person's own sections sit right under the pins, above the automatic ones; a session in one
    // shows only there.
    if !input.user_sections.is_empty() {""")

replace_between("view_model.rs", "        GroupBy::Project => {\n", "        GroupBy::Server => {\n", r'''        GroupBy::Project => {
            struct ProjectBucket {
                rank: usize,
                server: Option<opencode_kit::servers::ServerKey>,
                project_id: Option<String>,
                name: String,
                list: Vec<usize>,
                shelf: Option<RunningLink>,
            }
            let new_bucket = |s: &super::model::NavSession, pid: Option<&str>| match pid {
                Some(pid) => {
                    let name = input.projects.iter().find(|p| p.server == s.server && &*p.id == pid)
                        .map_or_else(|| s.project_name.to_string(), |p| p.name.to_string());
                    ProjectBucket { rank: 0, server: Some(s.server.clone()), project_id: Some(pid.to_owned()), name, list: Vec::new(), shelf: None }
                }
                None => ProjectBucket { rank: 1, server: None, project_id: None, name: String::new(), list: Vec::new(), shelf: None },
            };
            // Buckets borrow `(server, project)`: the section id, server key, owned project id and
            // name are built once per bucket (its first session) instead of once per session.
            let mut buckets: FxHashMap<Option<(&str, &str)>, ProjectBucket> = FxHashMap::default();
            // packages/app/src/shell/navigation/view.ts buckets only unshelved sessions. That
            // loses the project (and its menu) as soon as its last visible session starts.
            // Count shelved roots in tray order, but keep each row in just one place.
            let shelved = shelf_entries.iter().filter(|e| e.depth == 0 && input.sessions[e.idx].project_id.is_some());
            for (idx, on_shelf) in body_sessions.into_iter().map(|i| (i, false)).chain(shelved.map(|e| (e.idx, true))) {
                let s = &input.sessions[idx];
                let pid = s.project_id.as_deref();
                let bucket = buckets.entry(pid.map(|pid| (s.server.as_str(), pid))).or_insert_with(|| new_bucket(s.as_ref(), pid));
                if on_shelf {
                    bucket.shelf.get_or_insert_with(|| RunningLink { first_uid: s.uid.clone(), count: 0 }).count += 1;
                } else {
                    bucket.list.push(idx);
                }
            }
            // Fork: a project whose sessions are all in its own sections still shows, as their parent.
            for (rep, _) in user_under.values() {
                let s = &input.sessions[*rep];
                let pid = s.project_id.as_deref();
                buckets.entry(pid.map(|pid| (s.server.as_str(), pid))).or_insert_with(|| new_bucket(s.as_ref(), pid));
            }
            let mut ordered: Vec<(String, ProjectBucket)> = buckets
                .into_iter()
                .map(|(key, bucket)| {
                    let id = match key {
                        Some((server, pid)) => format!("project:{server}\0{pid}"),
                        None => "project:none".to_owned(),
                    };
                    (id, bucket)
                })
                .collect();
            ordered.sort_unstable_by(|a, b| a.1.rank.cmp(&b.1.rank).then_with(|| rune::text::compare_names(&a.1.name, &b.1.name)).then_with(|| a.0.cmp(&b.0)));
            // Fork: projects named `Area › Project` nest under one foldable Area header. Keep each
            // area's projects together (stable sort by area, or by its own name when it has none;
            // plain projects before an area of the same name), then emit the area, then them.
            ordered.sort_by(|a, b| {
                let key = |b: &ProjectBucket| match super::model::split_area(&b.name) {
                    Some((area, _)) => (area.to_owned(), true),
                    None => (b.name.clone(), false),
                };
                let (ka, kb) = (key(&a.1), key(&b.1));
                a.1.rank.cmp(&b.1.rank).then_with(|| rune::text::compare_names(&ka.0, &kb.0)).then_with(|| ka.1.cmp(&kb.1))
            });
            // Fork: with more than one server, each server's areas and projects sit under it
            // (stable: areas stay together inside a server), servers in Settings' order.
            let by_server = input.servers.len() > 1;
            if by_server {
                let pos = |b: &ProjectBucket| {
                    b.server.as_ref().map_or(usize::MAX, |k| input.servers.iter().position(|srv| &srv.key == k).unwrap_or(input.servers.len()))
                };
                ordered.sort_by(|a, b| a.1.rank.cmp(&b.1.rank).then_with(|| pos(&a.1).cmp(&pos(&b.1))));
            }
            // A project's sections, taken out of `user_under` (empty when it has none).
            let take_subs = |user_under: &mut FxHashMap<(String, String), (usize, Vec<(String, String, Vec<usize>)>)>, b: &ProjectBucket| {
                match (&b.server, &b.project_id) {
                    (Some(srv), Some(pid)) => user_under.remove(&(srv.as_str().to_owned(), pid.clone())).map(|(_, v)| v).unwrap_or_default(),
                    _ => Vec::new(),
                }
            };
            // A project (and its sections one level deeper); folded, it holds their sessions itself.
            macro_rules! push_project {
                ($id:expr, $b:expr, $name:expr, $depth:expr) => {{
                    let (id, b, depth): (String, ProjectBucket, u8) = ($id, $b, $depth);
                    let subs = take_subs(&mut user_under, &b);
                    let has_subs = !subs.is_empty();
                    let heading = SectionHeading::Project { server: b.server, project_id: b.project_id, name: $name, shelf: b.shelf };
                    if input.collapsed.contains(&id) {
                        let mut all = b.list;
                        for (_, _, l) in subs {
                            all.extend(l);
                        }
                        let mut spec = Spec::sessions(id, SectionKind::Group, Some(heading), build_entries(all, &cmp_recent));
                        spec.depth = depth;
                        specs.push(spec);
                    } else {
                        let mut spec = Spec::sessions(id, SectionKind::Group, Some(heading), build_entries(b.list, &cmp_recent));
                        spec.depth = depth;
                        spec.keep = has_subs;
                        specs.push(spec);
                        for (uid, uname, l) in subs {
                            let heading = SectionHeading::User { id: uid.clone(), name: uname };
                            let mut spec = Spec::sessions(crate::tabs::sections::sessions::list_id(&uid), SectionKind::User, Some(heading), build_entries(l, &cmp_recent));
                            spec.depth = depth + 1;
                            specs.push(spec);
                        }
                    }
                }};
            }
            let mut it = ordered.into_iter().peekable();
            while let Some((_, first)) = it.peek() {
                let server = if by_server { first.server.clone() } else { None };
                let mut group: Vec<(String, ProjectBucket)> = Vec::new();
                while let Some(next) = it.next_if(|(_, nb)| !by_server || nb.server == server) {
                    group.push(next);
                }
                let mut base = 0u8;
                if let Some(key) = &server {
                    let sid = format!("server:{}", key.as_str());
                    let name = input.servers.iter().find(|srv| &srv.key == key).map_or_else(|| key.as_str().to_owned(), |srv| srv.name.clone());
                    if input.collapsed.contains(&sid) {
                        let mut all: Vec<usize> = Vec::new();
                        for (_, b) in group {
                            for (_, _, l) in take_subs(&mut user_under, &b) {
                                all.extend(l);
                            }
                            all.extend(b.list);
                        }
                        specs.push(Spec::sessions(sid, SectionKind::Group, Some(SectionHeading::Server { name }), build_entries(all, &cmp_recent)));
                        continue;
                    }
                    let mut spec = Spec::sessions(sid, SectionKind::Group, Some(SectionHeading::Server { name }), Vec::new());
                    spec.keep = true;
                    specs.push(spec);
                    base = 1;
                }
                let mut git = group.into_iter().peekable();
                while let Some((id, b)) = git.next() {
                    let Some(area) = super::model::split_area(&b.name).map(|(a, _)| a.to_owned()) else {
                        let name = b.name.clone();
                        push_project!(id, b, name, base);
                        continue;
                    };
                    let mut members = vec![(id, b)];
                    while let Some(next) = git.next_if(|(_, nb)| super::model::split_area(&nb.name).is_some_and(|(a, _)| a == area)) {
                        members.push(next);
                    }
                    // An area is one per server when servers show; one overall otherwise.
                    let area_id = match &server {
                        Some(key) => format!("area:{}\0{area}", key.as_str()),
                        None => format!("area:{area}"),
                    };
                    if input.collapsed.contains(&area_id) {
                        // Folded: the area holds its projects' (and their sections') sessions itself,
                        // so it keeps the selected row, counts the rest and carries their marks.
                        let mut all: Vec<usize> = Vec::new();
                        for (_, b) in members {
                            for (_, _, l) in take_subs(&mut user_under, &b) {
                                all.extend(l);
                            }
                            all.extend(b.list);
                        }
                        let mut spec = Spec::sessions(area_id, SectionKind::Group, Some(SectionHeading::Area { name: area }), build_entries(all, &cmp_recent));
                        spec.depth = base;
                        specs.push(spec);
                        continue;
                    }
                    let mut spec = Spec::sessions(area_id, SectionKind::Group, Some(SectionHeading::Area { name: area }), Vec::new());
                    spec.depth = base;
                    spec.keep = true;
                    specs.push(spec);
                    for (id, b) in members {
                        let name = super::model::split_area(&b.name).map_or_else(|| b.name.clone(), |(_, p)| p.to_owned());
                        push_project!(id, b, name, base + 1);
                    }
                }
            }
            // Sections whose project wasn't found (it shouldn't happen) still show, at the top level.
            for (_, (_, subs)) in user_under.drain() {
                for (uid, uname, l) in subs {
                    let heading = SectionHeading::User { id: uid.clone(), name: uname };
                    specs.push(Spec::sessions(crate::tabs::sections::sessions::list_id(&uid), SectionKind::User, Some(heading), build_entries(l, &cmp_recent)));
                }
            }
        }
''')

edit("view_model.rs", """            // Fork: an open Area header stays though it holds no rows itself (its projects do).
            if empty && !matches!(item.heading, Some(SectionHeading::Project { shelf: Some(_), .. }) | Some(SectionHeading::Area { .. })) {""",
     """            // Fork: an open Server, Area or Project header stays though it holds no rows itself
            // (its children do).
            if empty && !item.keep && !matches!(item.heading, Some(SectionHeading::Project { shelf: Some(_), .. })) {""")

# --- list.rs: indent per level; a nested section's rows leave the project off, as a project's do.
edit("list.rs", "let above = if first_block { 0.0 } else if section.nested { 4.0 } else { 12.0 };",
     "let above = if first_block { 0.0 } else if section.depth > 0 { 4.0 } else { 12.0 };")
edit("list.rs", "blocks = blocks.child(if section.nested { block.pl(NESTED_INDENT) } else { block });",
     "blocks = blocks.child(if section.depth > 0 { block.pl(NESTED_INDENT * f32::from(section.depth)) } else { block });")
edit("list.rs", """                        let under_project = matches!(section.heading, Some(SectionHeading::Project { .. }));""",
     """                        let under_project = matches!(section.heading, Some(SectionHeading::Project { .. }))
                            || (section.kind == SectionKind::User && section.depth > 0);""")
