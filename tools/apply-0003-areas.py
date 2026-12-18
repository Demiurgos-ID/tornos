#!/usr/bin/env python3
"""Fork patch 0003 generator: nested Areas in Group by Project.

Run from the upstream checkout root (after 0001+0002 are applied). Each edit asserts its anchor
occurs exactly once, so a moved upstream line fails loudly instead of patching the wrong place.
"""
import sys

NAV = "packages/desktop/apps/desktop/src/shell/navigation/"


def edit(path, old, new, count=1):
    path = NAV + path
    s = open(path).read()
    n = s.count(old)
    if n != count:
        sys.exit(f"{path}: expected {count} match(es), found {n} for:\n{old[:160]}")
    open(path, "w").write(s.replace(old, new))
    print("ok", path)


# --- model.rs: Area heading, nested flag, split_area helper
edit("model.rs",
     """    Server { name: String },
    /// A person's own section (`tabs::sections`), drawn with side tabs' header.""",
     """    Server { name: String },
    /// Fork: a primary area over the projects named `Area › Project` (Group by Project).
    Area { name: String },
    /// A person's own section (`tabs::sections`), drawn with side tabs' header.""")
edit("model.rs",
     """    /// Running sessions the section holds; a collapsed Running tray says how many.
    pub running: usize,
}""",
     """    /// Running sessions the section holds; a collapsed Running tray says how many.
    pub running: usize,
    /// Fork: a project section drawn inside its Area (indented, closer to its siblings).
    pub nested: bool,
}

/// Fork: splits a project name `Area › Project` (or `Area / Project`) into the area and the
/// project's own name. A name without a separator, or with an empty side, has no area.
pub fn split_area(name: &str) -> Option<(&str, &str)> {
    for sep in [" \\u{203a} ", " / "] {
        if let Some((area, project)) = name.split_once(sep) {
            let (area, project) = (area.trim(), project.trim());
            if !area.is_empty() && !project.is_empty() {
                return Some((area, project));
            }
        }
    }
    None
}""")

# --- view_model.rs: Spec.nested + Area grouping in GroupBy::Project
edit("view_model.rs",
     """    heading: Option<SectionHeading>,
    entries: SpecEntries,
}""",
     """    heading: Option<SectionHeading>,
    entries: SpecEntries,
    nested: bool,
}""")
edit("view_model.rs",
     """        Self { id: id.into(), kind, heading, entries: SpecEntries::Sessions(entries) }""",
     """        Self { id: id.into(), kind, heading, entries: SpecEntries::Sessions(entries), nested: false }""")
edit("view_model.rs",
     """heading: None, entries: SpecEntries::Drafts(draft_rows) },""",
     """heading: None, entries: SpecEntries::Drafts(draft_rows), nested: false },""")
edit("view_model.rs",
     """            ordered.sort_unstable_by(|a, b| a.1.rank.cmp(&b.1.rank).then_with(|| rune::text::compare_names(&a.1.name, &b.1.name)).then_with(|| a.0.cmp(&b.0)));
            for (id, b) in ordered {
                let heading = SectionHeading::Project { server: b.server, project_id: b.project_id, name: b.name, shelf: b.shelf };
                specs.push(Spec::sessions(id, SectionKind::Group, Some(heading), build_entries(b.list, &cmp_recent)));
            }""",
     """            ordered.sort_unstable_by(|a, b| a.1.rank.cmp(&b.1.rank).then_with(|| rune::text::compare_names(&a.1.name, &b.1.name)).then_with(|| a.0.cmp(&b.0)));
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
            let mut it = ordered.into_iter().peekable();
            while let Some((id, b)) = it.next() {
                let Some(area) = super::model::split_area(&b.name).map(|(a, _)| a.to_owned()) else {
                    let heading = SectionHeading::Project { server: b.server, project_id: b.project_id, name: b.name, shelf: b.shelf };
                    specs.push(Spec::sessions(id, SectionKind::Group, Some(heading), build_entries(b.list, &cmp_recent)));
                    continue;
                };
                let mut members = vec![(id, b)];
                while let Some(next) = it.next_if(|(_, nb)| super::model::split_area(&nb.name).is_some_and(|(a, _)| a == area)) {
                    members.push(next);
                }
                let area_id = format!("area:{area}");
                if input.collapsed.contains(&area_id) {
                    // Folded: the area holds its projects' sessions itself, so it keeps the
                    // selected row, counts the rest and carries their marks, as any fold does.
                    let all: Vec<usize> = members.into_iter().flat_map(|(_, b)| b.list).collect();
                    specs.push(Spec::sessions(area_id, SectionKind::Group, Some(SectionHeading::Area { name: area }), build_entries(all, &cmp_recent)));
                    continue;
                }
                specs.push(Spec::sessions(area_id, SectionKind::Group, Some(SectionHeading::Area { name: area }), Vec::new()));
                for (id, b) in members {
                    let name = super::model::split_area(&b.name).map_or_else(|| b.name.clone(), |(_, p)| p.to_owned());
                    let heading = SectionHeading::Project { server: b.server, project_id: b.project_id, name, shelf: b.shelf };
                    let mut spec = Spec::sessions(id, SectionKind::Group, Some(heading), build_entries(b.list, &cmp_recent));
                    spec.nested = true;
                    specs.push(spec);
                }
            }""")
edit("view_model.rs",
     """            if empty && !matches!(item.heading, Some(SectionHeading::Project { shelf: Some(_), .. })) {""",
     """            // Fork: an open Area header stays though it holds no rows itself (its projects do).
            if empty && !matches!(item.heading, Some(SectionHeading::Project { shelf: Some(_), .. }) | Some(SectionHeading::Area { .. })) {""")

# --- view_model/sections.rs: carry nested
edit("view_model/sections.rs",
     """collapsible, collapsed, rows, hidden_mark, hidden_sessions, unread, read, running }""",
     """collapsible, collapsed, rows, hidden_mark, hidden_sessions, unread, read, running, nested: item.nested }""")

# --- list/section.rs: title, hash, icon
edit("list/section.rs",
     """        SectionHeading::Running => t!("navigation.section.running").to_owned(),
        SectionHeading::Archived => t!("navigation.section.archived").to_owned(),
    }
}""",
     """        SectionHeading::Running => t!("navigation.section.running").to_owned(),
        SectionHeading::Archived => t!("navigation.section.archived").to_owned(),
        SectionHeading::Area { name } => name.to_uppercase(),
    }
}""")
edit("list/section.rs",
     """            SectionHeading::Date(d) => (7u8, d.id()).hash(&mut h),
        }""",
     """            SectionHeading::Date(d) => (7u8, d.id()).hash(&mut h),
            SectionHeading::Area { name } => (8u8, name.as_str()).hash(&mut h),
        }""")
edit("list/section.rs",
     """            SectionHeading::Server { .. } => Some(el().key("server-icon")""",
     """            SectionHeading::Area { .. } => Some(el().key("area-icon").size(16.0, 16.0).center().child(icon(&ic::FOLDER, 14.0).color(p.icon_muted))),
            SectionHeading::Server { .. } => Some(el().key("server-icon")""")

# --- list.rs: nested spacing + indent
edit("list.rs",
     """            let above = if first_block { 0.0 } else { 12.0 };""",
     """            // Fork: a project inside its Area sits closer to its siblings, indented under it.
            let above = if first_block { 0.0 } else if section.nested { 4.0 } else { 12.0 };""")
edit("list.rs",
     """            blocks = blocks.child(crate::view::sidebar::sections::section_block(s, &section.id, above, header, rows, false, 0.0));""",
     """            let block = crate::view::sidebar::sections::section_block(s, &section.id, above, header, rows, false, 0.0);
            blocks = blocks.child(if section.nested { block.pl(NESTED_INDENT) } else { block });""")
path = NAV + "list.rs"
s = open(path).read()
i = s.find("\nfn ")
if i < 0:
    sys.exit("list.rs: no top-level fn found for NESTED_INDENT")
s = s[:i] + "\n/// Fork: how far a project inside its Area is indented.\nconst NESTED_INDENT: f32 = 12.0;\n" + s[i:]
open(path, "w").write(s)
print("ok", path, "(const)")

# --- mod.rs: memory accounting
edit("mod.rs",
     """            model::SectionHeading::Server { name } => name.capacity(),""",
     """            model::SectionHeading::Server { name } | model::SectionHeading::Area { name } => name.capacity(),""")
