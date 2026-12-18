# Tornos

**A better home for your coding-agent chats.** Tornos is a fork of the
[OpenCode](https://github.com/anomalyco/opencode) desktop app that adds what long-running agent work
needs most: a sidebar you can organise. Group chats by project, nest projects in areas, keep
sections inside projects, and move or drag chats between projects and servers.

OpenCode's Claude agent runs Claude Code underneath, so Tornos is also a tidy place for your Claude
Code chats.

> Tornos is an independent project. It is **not affiliated with, endorsed by or supported by
> OpenCode or Anomaly**. "OpenCode" is their name; Tornos only builds on their MIT-licensed source.
> Please report Tornos problems here, not to the OpenCode team.

*Tornos* (τόρνος) is the craftsman's turning tool: in Plato's *Timaeus* (33b) the Demiurge "turned
it round" when shaping the world. The icon is the Demiurgos compass. This project has nothing to
do with Tornos SA, the Swiss machine-tool maker.

## Screenshots

<!-- Screenshots to be added: see docs/screenshots/README.md -->

| | |
|---|---|
| ![Sidebar with areas, projects and sections](docs/screenshots/sidebar-areas.png) | ![Moving a chat to another project](docs/screenshots/move-chat.png) |

## What it adds

Tornos is a small patch queue on top of an official OpenCode desktop release (currently `v2.6.4`).
Everything else is the upstream app.

**Organising the sidebar**

- **Group by Project, Date or Server** in List options, next to None and Status (0001).
- **Areas:** projects named `Area › Project` (or `Area / Project`) nest under a foldable area
  header (0003). An area is only a name prefix, so it works with any OpenCode server.
- **Move to area:** right-click a project to put it in an area. This renames the project; its
  folder and chats stay where they are (0004).
- **New project in an area:** right-click an area to create `<Area>/<Name>` on the server, with a
  first chat (0008).
- **Sections nest under their project**, above its other chats, and with two or more servers the
  list reads Server › Area › Project › Section (0011, 0013, 0018). Right-click a section to move
  it or to start a new chat in it (0012, 0017); drag its header onto a sibling section to reorder
  them (0018).
- **Move chats** to another project, on the same or another server: right-click a chat >
  Move to project (0014), or **drag** it onto a project (0016); a drag asks before it moves
  anything (0019). Drag chats into and out of sections too (0017).
- **Your own order:** drag a chat onto another chat of the same project or section and it takes
  that place. Placed chats come first, the rest follow newest-first; right-click > Reset position
  puts a chat back (0018).
- **New session** on a project's right-click menu (0014).

**Small comforts**

- A Settings button under Home (0007).
- Each reply shows when it finished (0009), in a time zone you choose: System, UTC, or Indonesia's
  WIB / WITA / WIT (0010).
- Sort > Manual keeps the List options button at the top (0015).

**Living beside the official app**

- Its own data folder, taskbar button and URL scheme (`tornos://`), so Tornos and the official app
  run side by side without touching each other's settings (0005, 0006).
- Upstream auto-update is off, because an official update would replace Tornos with the official
  app (0002). Update by downloading a new Tornos release.

### Moving chats is experimental

An OpenCode chat is tied to the folder it started in. To "move" one, Tornos **re-creates the chat
in the target folder and deletes the original**: it exports the chat (and its subagent chats),
imports it at the new place, and only then removes the old one. The moved chat gets a note saying
where it came from, so old file paths still make sense to the model. A running chat isn't moved.

It relies on experimental OpenCode server APIs that can change. Don't move a chat you can't afford
to lose without a backup, and try it on an unimportant chat first.

### Sections live on your device

Areas, projects and chats live on the OpenCode server. Sections and the order you drag chats into
are kept by the Tornos app on each device, so other devices don't see them.

## Install (Windows)

1. Download `tornos-<version>-windows-x64.zip` from
   [Releases](../../releases).
2. Unzip it into a folder of its own, e.g. `C:\Apps\Tornos\`, and run `Tornos.exe`.
3. The build is **unsigned**, so Windows SmartScreen warns the first time: More info > Run anyway.
4. Add your OpenCode servers in Settings. Tornos starts with fresh settings; your chats live on
   the servers, so nothing is lost, and the official app keeps working as before.

To remove Tornos, delete its folder and, if you like, its data folder `rune-opencode.tornos`.

## Build it yourself

This repository holds only patches and scripts. A build downloads the upstream release, applies
`patches/*.patch` in order and compiles the result.

### Windows zip, cross-built on Linux with Docker

```sh
build/prepare-source.sh     # upstream v2.6.4 + patches + icons -> ~/tornos-build/src
build/win-cross-build.sh    # -> ~/tornos-build/out/tornos-<version>-windows-x64.zip
```

It works on x86_64 and aarch64 Linux and needs git, Docker and about 40 GB of disk. The first
build takes a long time (it downloads the Rust toolchain, the Microsoft CRT and Windows SDK through
[xwin](https://github.com/Jake-Shadle/xwin), and compiles everything); later builds reuse the
caches. Running it accepts Microsoft's licence terms for the CRT and SDK. Settings such as the
version number, memory and CPU limits and a Debian mirror are in `build/config.env`.

### Linux and macOS: ask your coding agent

There are no Linux or macOS downloads yet, and the patches aren't tested there. The patched source
is ordinary OpenCode desktop source, so the upstream build instructions apply. The easiest way is
to hand it to a coding agent:

> Clone https://github.com/anomalyco/opencode at tag `v2.6.4`, apply every file in this
> repository's `patches/` folder in order with `git apply`, copy `branding/icon-prod/*` over
> `packages/desktop/apps/desktop/assets/icon-prod/` and `icon-dev/`, then build
> `packages/desktop` for my machine following its README. Set these while building:
> `OPENCODE_FORK_ID=tornos`, `OPENCODE_RUNE_WINDOW_TITLE=Tornos`,
> `OPENCODE_RUNE_BUNDLE_ID=demiurgos.tornos`, `OPENCODE_RUNE_URL_SCHEME=tornos`,
> `OPENCODE_RUNE_BUILD_CHANNEL=stable`.

Such a build is unsigned: macOS Gatekeeper will ask you to allow it.

### Building on Windows

Use upstream's own packaging script on the patched source (it needs Rust and the Visual Studio
2022 Build Tools with the C++ workload): `apps/installer/scripts/package.ps1` in
`packages/desktop`, with the same variables as above plus `OPENCODE_RUNE_VERSION`.

## Changing the patches

Each patch from 0003 on has a generator, `tools/apply-00NN-*.py`, which edits the upstream source
at exact anchors and stops if an anchor doesn't match exactly once. That makes moving to a new
upstream release a matter of fixing the anchors that moved:

```sh
tools/regen-patches.sh <clean upstream checkout>   # rewrites patches/*.patch
```

`tools/make-branding.py` builds the icon set from a one-colour SVG mark.

## Licence

MIT, the same as OpenCode: see [LICENSE](LICENSE). The upstream source is
Copyright (c) 2026 Anomaly; a built Tornos also ships upstream's `LICENSE` and
`THIRD_PARTY_NOTICES.md`. The compass icon belongs to Demiurgos.
