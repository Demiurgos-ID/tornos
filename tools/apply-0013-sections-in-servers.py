#!/usr/bin/env python3
"""Fork patch 0013 generator: in Group by Server, a person's sections nest under their server.

A section whose chats are all on one server (or whose Move to home is a project on it) is drawn
inside that server's group, right under its header and above the server's other chats, one level
deeper. "Top of the list" and mixed-server sections stay at the top. Folding the server folds its
sections into it, as everywhere else.
Run from the upstream checkout root after 0001-0012. Anchors must match exactly once.
"""
import sys

N = "packages/desktop/apps/desktop/src/shell/navigation/"


def edit(path, old, new):
    p = N + path
    s = open(p).read()
    if s.count(old) != 1:
        sys.exit(f"{p}: anchor found {s.count(old)} times, expected 1:\n{old[:200]}")
    open(p, "w").write(s.replace(old, new))
    print("ok", p)


V = "view_model.rs"
edit(V, """    let mut user_under: FxHashMap<(String, String), (Option<usize>, Vec<(String, String, Vec<usize>)>)> = FxHashMap::default();
""", """    let mut user_under: FxHashMap<(String, String), (Option<usize>, Vec<(String, String, Vec<usize>)>)> = FxHashMap::default();
    // Fork: in Group by Server, sections waiting for their server, by server key.
    let mut user_by_server: FxHashMap<String, Vec<(String, String, Vec<usize>)>> = FxHashMap::default();
""")
edit(V, """        for (u, list) in input.user_sections.iter().zip(lists) {
            // Fork: in Group by Project, a section whose sessions all share one project nests in it.
""", """        for (u, list) in input.user_sections.iter().zip(lists) {
            // Fork: in Group by Server, a section on one server (or homed in a project there) nests in it.
            if matches!(group_by, GroupBy::Server) && u.home.as_deref() != Some("") {
                let srv = match u.home.as_deref().and_then(|h| h.split_once('\\0')) {
                    Some((srv, _)) => Some(srv.to_owned()),
                    None => {
                        let mut keys = list.iter().map(|&i| input.sessions[i].server.as_str());
                        match keys.next() {
                            Some(first) if keys.all(|k| k == first) => Some(first.to_owned()),
                            _ => None,
                        }
                    }
                };
                if let Some(srv) = srv {
                    user_by_server.entry(srv).or_default().push((u.id.clone(), u.name.clone(), list));
                    continue;
                }
            }
            // Fork: in Group by Project, a section whose sessions all share one project nests in it.
""")
edit(V, """            let mut ordered: Vec<(String, _)> =
                buckets.into_iter().map(|(server, bucket)| (format!("server:{server}"), bucket)).collect();
            ordered.sort_unstable_by(|a, b| a.1.0.cmp(&b.1.0).then_with(|| rune::text::compare_names(&a.1.1, &b.1.1)).then_with(|| a.0.cmp(&b.0)));
            for (id, (_, name, list)) in ordered {
                specs.push(Spec::sessions(id, SectionKind::Group, Some(SectionHeading::Server { name }), build_entries(list, &cmp_recent)));
            }""", """            // Fork: a server whose chats are all in its sections still shows, as their parent.
            for srv in user_by_server.keys() {
                if let Some((rank, x)) = input.servers.iter().enumerate().find(|(_, x)| x.key.as_str() == srv.as_str()) {
                    buckets.entry(x.key.as_str()).or_insert_with(|| (rank, x.name.clone(), Vec::new()));
                }
            }
            let mut ordered: Vec<(String, _)> =
                buckets.into_iter().map(|(server, bucket)| (format!("server:{server}"), bucket)).collect();
            ordered.sort_unstable_by(|a, b| a.1.0.cmp(&b.1.0).then_with(|| rune::text::compare_names(&a.1.1, &b.1.1)).then_with(|| a.0.cmp(&b.0)));
            for (id, (_, name, list)) in ordered {
                let subs = user_by_server.remove(&id["server:".len()..]).unwrap_or_default();
                if subs.is_empty() || input.collapsed.contains(&id) {
                    // Folded, it holds its sections' sessions itself (keeps the selected row, counts the rest).
                    let mut all = list;
                    for (_, _, l) in subs {
                        all.extend(l);
                    }
                    specs.push(Spec::sessions(id, SectionKind::Group, Some(SectionHeading::Server { name }), build_entries(all, &cmp_recent)));
                    continue;
                }
                // Open: its header, its sections one level deeper, then its other chats (no header).
                let rest = format!("server-rows:{}", &id["server:".len()..]);
                let mut spec = Spec::sessions(id, SectionKind::Group, Some(SectionHeading::Server { name }), Vec::new());
                spec.keep = true;
                specs.push(spec);
                for (uid, uname, l) in subs {
                    let heading = SectionHeading::User { id: uid.clone(), name: uname };
                    let mut spec = Spec::sessions(crate::tabs::sections::sessions::list_id(&uid), SectionKind::User, Some(heading), build_entries(l, &cmp_recent));
                    spec.depth = 1;
                    specs.push(spec);
                }
                specs.push(Spec::sessions(rest, SectionKind::Group, None, build_entries(list, &cmp_recent)));
            }
            // Sections whose server isn't listed any more still show, at the top level.
            for (_, subs) in user_by_server.drain() {
                for (uid, uname, l) in subs {
                    let heading = SectionHeading::User { id: uid.clone(), name: uname };
                    specs.push(Spec::sessions(crate::tabs::sections::sessions::list_id(&uid), SectionKind::User, Some(heading), build_entries(l, &cmp_recent)));
                }
            }""")

# Rows of a server's headerless rest still leave the server off, as under its header.
edit("list.rs", """                        let under_server = matches!(section.heading, Some(SectionHeading::Server { .. }));""",
     """                        let under_server = matches!(section.heading, Some(SectionHeading::Server { .. }))
                            || section.id.starts_with("server-rows:");""")
