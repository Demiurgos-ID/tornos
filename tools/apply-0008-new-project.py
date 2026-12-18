#!/usr/bin/env python3
"""Fork patch 0008 generator: right-click an area header -> New project...

The dialog asks for a name; then on the active server:
  1. writes `<Area>/<Name>/.tornos-project` relative to the server's working folder, which creates
     the folder (POST /api/experimental/fs/write creates parent directories);
  2. starts a first session in that folder, which registers it as a project;
  3. names the project `Area › Name`, so it appears under its area at once.
Run from the upstream checkout root after 0001-0007. Anchors must match exactly once.
"""
import sys

D = "packages/desktop/"
NAV = D + "apps/desktop/src/shell/navigation/"


def edit(path, old, new, count=1):
    s = open(path).read()
    if s.count(old) != count:
        sys.exit(f"{path}: expected {count} match(es) for:\n{old[:200]}")
    open(path, "w").write(s.replace(old, new))
    print("ok", path)


# ---- 1. opencode-kit: write a file at an exact path (upload always writes under tmp/uploads).
U = D + "crates/opencode-kit/src/client/upload.rs"
edit(U, """    pub async fn upload(&self, directory: &str, name: &str, body: &mut (dyn Read + Send), size: u64, sent: &mut (dyn FnMut(u64) -> bool + Send)) -> Result<String, UploadError> {
        self.upload_inner(directory, name, body, size, sent).await
    }""",
     """    pub async fn upload(&self, directory: &str, name: &str, body: &mut (dyn Read + Send), size: u64, sent: &mut (dyn FnMut(u64) -> bool + Send)) -> Result<String, UploadError> {
        self.upload_inner(directory, name, false, body, size, sent).await
    }

    /// Fork (Tornos): writes `contents` at `path` (absolute, or relative to `directory`, the
    /// server's working folder when empty), creating its folders; returns the resolved path.
    pub async fn write_at(&self, directory: &str, path: &str, contents: &[u8]) -> Result<String, UploadError> {
        let mut body = std::io::Cursor::new(contents.to_vec());
        self.upload_inner(directory, path, true, &mut body, contents.len() as u64, &mut |_| true).await
    }""")
edit(U, """            let (res, aborted) = ureq_web::with_abort_tag_async(tag, self.upload_inner(directory, name, body, size, sent)).await;""",
     """            let (res, aborted) = ureq_web::with_abort_tag_async(tag, self.upload_inner(directory, name, false, body, size, sent)).await;""")
edit(U, """            let _ = tag;
            self.upload_inner(directory, name, body, size, sent).await""",
     """            let _ = tag;
            self.upload_inner(directory, name, false, body, size, sent).await""")
edit(U, """    async fn upload_inner(&self, directory: &str, name: &str, body: &mut (dyn Read + Send), size: u64, sent: &mut (dyn FnMut(u64) -> bool + Send)) -> Result<String, UploadError> {""",
     """    async fn upload_inner(&self, directory: &str, name: &str, exact: bool, body: &mut (dyn Read + Send), size: u64, sent: &mut (dyn FnMut(u64) -> bool + Send)) -> Result<String, UploadError> {""")
edit(U, """        let target = format!("{}/uploads/{}/{name}", tmp.trim_end_matches('/'), message_id());
        let path = format!(
            "/api/experimental/fs/write?location%5Bdirectory%5D={}&path={}",
            encode_component(directory),
            encode_component(&target)
        );""",
     """        let target = if exact { name.to_owned() } else { format!("{}/uploads/{}/{name}", tmp.trim_end_matches('/'), message_id()) };
        let path = if directory.is_empty() {
            format!("/api/experimental/fs/write?path={}", encode_component(&target))
        } else {
            format!(
                "/api/experimental/fs/write?location%5Bdirectory%5D={}&path={}",
                encode_component(directory),
                encode_component(&target)
            )
        };""")

# ---- 2. The dialog.
open(NAV + "new_project.rs", "w").write(r'''//! Fork (Tornos): New project in an area. Right-click an area header, name the project, and it is
//! created on the active server: its folder `<working folder>/<Area>/<Name>`, a first session
//! there (which registers the folder as a project), and the name `Area › Name`.

use opencode_kernel::AppOverlays as _;
use opencode_ui::palette::{Elevate as _, Pal, kit};
use opencode_ui::widgets::{DialogSize, Fit, button, dialog_window, sized_modal};
use rune::{Cx, El, TextEdit, TextStyle, Tx, col, row, spacer, text};
use rune_kit::{ButtonVariant, TextInput};
use serde_json::{Value, json};

use crate::App;

pub const OVERLAY_ID: &str = "dialog.tornos_new_project";
const INPUT_KEY: &str = "tornos-new-project-input";
/// As the layout editor's dialog title (`layout_editor::TITLE_FONT`).
const TITLE_FONT: TextStyle = TextStyle::new(15.0, 500.0).lh(20.0);

pub fn open(s: &mut App, area: &str, tx: &mut Tx) {
    let st = super::state_mut(s);
    st.new_project_area = Some(area.to_owned());
    st.new_project_busy = false;
    let mut edit = TextEdit::new(String::new());
    edit.focused = true;
    st.new_project_edit = edit;
    s.on_overlay_opened(OVERLAY_ID, None);
    tx.focus(INPUT_KEY, true);
}

pub fn close(s: &mut App, _tx: &mut Tx) {
    let st = super::state_mut(s);
    st.new_project_area = None;
    st.new_project_busy = false;
    s.on_overlay_closed(OVERLAY_ID);
}

/// Why `name` can't be a project's folder name, if it can't.
fn invalid(name: &str) -> Option<&'static str> {
    if name.is_empty() {
        Some("Type a name")
    } else if name == "." || name == ".." || name.contains(['/', '\\', '\u{203a}']) {
        Some("Use a plain name: no slashes or \u{203a}")
    } else {
        None
    }
}

fn submit(s: &mut App, tx: &mut Tx) {
    tx.instant();
    let st = super::state(s);
    let Some(area) = st.new_project_area.clone() else { return };
    if st.new_project_busy {
        return;
    }
    let name = st.new_project_edit.text.trim().to_owned();
    if let Some(why) = invalid(&name) {
        crate::status_toast::fail(s, why, "");
        return;
    }
    super::state_mut(s).new_project_busy = true;
    s.job_async(move |srv| async move {
        let result = create(&srv, &area, &name).await;
        Box::new(move |s: &mut App, tx: &mut Tx| match result {
            Ok(full) => {
                close(s, tx);
                crate::status_toast::succeed(s, format!("Created {full}"), "");
            }
            Err(why) => {
                super::state_mut(s).new_project_busy = false;
                crate::status_toast::fail(s, "Couldn't create the project", why);
            }
        }) as crate::jobs::Apply
    });
}

async fn create(srv: &opencode_kit::client::Server, area: &str, name: &str) -> Result<String, String> {
    let written = srv
        .write_at("", &format!("{area}/{name}/.tornos-project"), b"Created by Tornos (New project).\n")
        .await
        .map_err(|e| format!("making the folder: {e:?}"))?;
    let folder = written.rsplit_once(['/', '\\']).map(|(dir, _)| dir.to_owned()).ok_or("the server returned no folder")?;
    let full = format!("{area} \u{203a} {name}");
    srv.write("POST", "/api/session", Some(json!({ "title": full, "location": { "directory": folder } })))
        .await
        .map_err(|e| format!("starting its first session: {e}"))?;
    let projects = srv.get("/api/project").await.map_err(|e| format!("listing projects: {e}"))?;
    let list = match &projects {
        Value::Array(items) => items.clone(),
        other => other.get("data").or_else(|| other.get("items")).and_then(Value::as_array).cloned().unwrap_or_default(),
    };
    let same = |a: &str| a.trim_end_matches(['/', '\\']) == folder.trim_end_matches(['/', '\\']);
    let id = list
        .iter()
        .find(|p| p.get("canonical").or_else(|| p.get("worktree")).and_then(Value::as_str).is_some_and(same))
        .and_then(|p| p.get("id").and_then(Value::as_str))
        .ok_or("the server didn't register the folder as a project")?
        .to_owned();
    srv.write("PATCH", &format!("/api/project/{id}"), Some(json!({ "name": full })))
        .await
        .map_err(|e| format!("naming it: {e}"))?;
    Ok(full)
}

pub fn view(s: &App, p: &Pal, cx: &Cx<App>) -> Vec<El> {
    let st = super::state(s);
    let Some(area) = st.new_project_area.as_deref() else { return vec![] };
    let busy = st.new_project_busy;
    let k = &kit(p);
    let title = format!("New project in {}", area.to_uppercase());
    let input = TextInput::new(&st.new_project_edit)
        .large()
        .width(None)
        .label("Project name".to_owned())
        .selection_style(p.field_selection)
        .disabled(busy)
        .on_edit(|s: &mut App| &mut super::state_mut(s).new_project_edit)
        .on_submit(|s: &mut App, tx: &mut Tx| submit(s, tx))
        .build(k)
        .key(INPUT_KEY);
    let name = st.new_project_edit.text.trim();
    let hint = match invalid(name) {
        Some(why) if !name.is_empty() => why.to_owned(),
        _ => format!("Folder: {area}/{} on the server", if name.is_empty() { "<name>" } else { name }),
    };
    let can_create = !busy && invalid(name).is_none();
    let cancel_btn = button(opencode_i18n::t!("common.cancel"), ButtonVariant::Ghost)
        .on_press(|s: &mut App, tx: &mut Tx| close(s, tx))
        .build(k)
        .key("tornos-new-project-cancel");
    let create_btn = button("Create", if busy { ButtonVariant::Loading } else { ButtonVariant::Contrast })
        .disabled(!can_create)
        .on_press(|s: &mut App, tx: &mut Tx| submit(s, tx))
        .build(k)
        .key("tornos-new-project-create");
    let card = col()
        .key("tornos-new-project")
        .role("dialog")
        .label(title.clone())
        .radius(6.0)
        .fill(p.layer1)
        .elevate(p.overlay)
        .clip_soft(0.0)
        .modal_tx(true, |s: &mut App, tx: &mut Tx| close(s, tx))
        .child(row().key("tornos-new-project-header").w_full().padding(16.0).child(text(title).font(TITLE_FONT).color(p.text)))
        .child(
            col()
                .key("tornos-new-project-body")
                .w_full()
                .px(16.0)
                .gap(8.0)
                .child(input)
                .child(text(hint).font(crate::view::UI_SMALL).color(p.muted)),
        )
        .child(row().key("tornos-new-project-footer").w_full().padding(16.0).gap(8.0).child(spacer()).child(cancel_btn).child(create_btn));
    sized_modal("tornos-new-project", p, DialogSize::Normal, Fit::Content, dialog_window(cx, s.effective_zoom()), card)
}
''')
print("ok", NAV + "new_project.rs")

M = NAV + "mod.rs"
edit(M, "pub mod model;\n", "pub mod model;\npub mod new_project;\n")
edit(M, """    pub layout_editor: Option<RowLayout>,
""", """    pub layout_editor: Option<RowLayout>,
    /// Fork (Tornos): the New project dialog's area (open while `Some`), its name field and whether it's creating.
    pub(crate) new_project_area: Option<String>,
    pub(crate) new_project_edit: rune::TextEdit,
    pub(crate) new_project_busy: bool,
""")
edit(M, """                .with_dismiss(layout_editor::close),
        );""", """                .with_dismiss(layout_editor::close),
        );
        builder.register_overlay(
            OverlayRegistration::<App>::new(new_project::OVERLAY_ID)
                .with_render(crate::overlays::layer::ACTION_DIALOG, |s, cx| {
                    let p = &crate::palette::pal(s.dark(cx));
                    new_project::view(s, p, cx)
                })
                .with_dismiss(new_project::close),
        );""")

# ---- 3. Right-click an area header.
S = NAV + "list/section.rs"
edit(S, """        hdr
    })
}

fn hide_section""", """        // Fork (Tornos): an area header's menu: New project...
        if let SectionHeading::Area { name } = heading {
            let area = name.clone();
            hdr = hdr.on_secondary_press(move |s: &mut App, press, tx| {
                let area = area.clone();
                let menu = Menu::new(area.to_uppercase()).item(Item::new("area:new-project", "New project\\u{2026}"));
                popup::open(s, menu, press, tx, move |s: &mut App, picked, tx| {
                    if picked == Some("area:new-project") {
                        super::super::new_project::open(s, &area, tx);
                    }
                });
            });
        }
        hdr
    })
}

fn hide_section""")
