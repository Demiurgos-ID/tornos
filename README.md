# Tornos

**A better home for your coding-agent chats.** Tornos is a fork of the
[OpenCode](https://github.com/anomalyco/opencode) desktop app that adds what long-running agent work
needs most: a sidebar you can organise. Group chats by project, nest projects in areas, keep
sections inside projects, and move or drag chats between projects and servers.

It works with whatever your OpenCode server runs: Claude (including OpenCode's Claude Agent, which runs
Claude Code underneath), OpenAI models with an API key or your ChatGPT plan (the one Codex uses),
Gemini, local models and the many other providers OpenCode supports. Tornos doesn't care which model
answers; it organises the chats.

> Tornos is an independent project. It is **not affiliated with, endorsed by or supported by
> OpenCode or Anomaly**. "OpenCode" is their name; Tornos only builds on their MIT-licensed source.
> Please report Tornos problems here, not to the OpenCode team.

*Tornos* (τόρνος) is the craftsman's turning tool: in Plato's *Timaeus* (33b) the Demiurge "turned
it round" when shaping the world. The icon is the Demiurgos compass.

## Screenshots

*Captured from a test build of Tornos 1.0 against two demo servers filled with made-up
chats.*

![Tornos: the Open block above a Server › Area › Project › Section tree, and a chat](docs/screenshots/main-window.png)

| | |
|---|---|
| ![Two servers in one sidebar, each with its areas and projects](docs/screenshots/sidebar-servers.png) | ![A chat's right-click menu: Add to section, Move to project](docs/screenshots/chat-menu.png) |
| **Several servers in one list**, each with its areas, projects and sections | **A chat's menu:** Add to section, Move to project… |
| ![Move to project: a list you can type in, grouped by server](docs/screenshots/move-chat.png) | ![Area context: instructions and facts loaded into every chat of the area](docs/screenshots/area-context.png) |
| **Move to project:** type to filter, grouped by server | **Area context:** instructions and facts for every chat in an area |
| ![List options: sort, group by, fold all](docs/screenshots/list-options.png) | |
| **List options:** Group by Project/Server/Date, manual order, Fold all | |

## What it adds

Tornos is a small patch queue on top of an official OpenCode desktop release (currently `v2.6.4`):
seven patches in `patches/`, in order. Everything else is the upstream app. Current release:
**Tornos 1.0**, the first public one (the app reports itself as `2.6.4-fork.1`: OpenCode 2.6.4, Tornos
patch set 1). Before it, Tornos was a private fork for a while, which is why some notes mention
earlier internal builds.

**0001, Identity: runs beside the official app**

- Its own name, icon, taskbar button and URL scheme (`tornos://`), and its own data folder
  (`rune-opencode.tornos`), so Tornos and the official app run side by side without touching each
  other's settings.
- Upstream auto-update is off, because an official update would replace Tornos with the official
  app. Update by downloading a new Tornos release.

**0002, Look and feel**

- The Tornos theme is the default.
- The send / stop button is the Demiurgos compass, which opens and closes.

**0003, Sidebar: areas, grouping, small comforts**

- **Group by Project, Server or Date** in List options, next to None and Status; Sort > Manual
  keeps the List options button at the top.
- **Areas:** projects named `Area › Project` (or `Area / Project`) nest under a foldable area
  header. An area is only a name prefix, so it works with any OpenCode server.
- **Move to area:** right-click a project to put it in an area. This renames the project; its
  folder and chats stay where they are.
- **New project in an area:** right-click an area to create `<Area>/<Name>` on the server, with a
  first chat.
- **Fold all / Unfold all** in the sliders menu of the sidebar.
- A Settings button under Home.
- The built-in side browser: `*.localhost` names open on `127.0.0.1` (for example local editors
  reached over a tunnel), and its connection pool no longer reuses a socket the server is about to
  close (it honours `Keep-Alive: timeout`); only idempotent requests are resent when a reused
  connection turns out to be dead.

**0004, Message times**

- Each reply shows when it finished, in your computer's time zone. Settings › General › Message
  times can pin it to any offset from UTC instead, UTC−12 to UTC+14 (including the :30 and :45
  ones), for example to read times in a server's zone.

**0005, Sections, manual order and moving chats**

- **Sections nest under their project**, above its other chats; with two or more servers the list
  reads Server › Area › Project › Section. Right-click a section to move it or to start a new chat
  in it; drag its header onto a sibling section to reorder.
- **Your own order:** drag a chat onto another chat of the same project or section and it takes
  that place. Placed chats come first, the rest follow newest-first; right-click > Reset position
  puts a chat back.
- **Move chats** to another project, on the same or another server: right-click a chat >
  Move to project, or drag it onto a project or section; a drag asks before it moves anything.
- **New session** on a project's right-click menu.

**0006, Sections and order kept on the server**

- Sections and manual order are stored in each chat's `metadata.tornos` on its OpenCode server, so
  every device on that server (and any agent) sees the same ones.
- **Needs you:** the chats the taskbar badge counts (waiting on you, failed, finished and
  unopened).
- Move to is a list you can type in, grouped by server; moves are safer (confirm, then delete).
- Folded headers are remembered.

**0007, Open block and Area context**

- **Open** at the top of the list: the chats you have open on every server, those that need you
  first. Its header folds; right-click it to show 3, 5, 8, 10 or 15 chats, or all.
- An **Artifacts** button that opens the library of [Open Artifacts](https://github.com/openartifactsai/open-artifacts)
  (the slides, docs and dashboards your agents make) in the side browser, from the box of the
  selected chat's server. It needs Open Artifacts on that box (for OpenCode 2:
  `opencode plugin add opencode-open-artifacts@<version>`, see their docs) running on its default
  port, 4800; without it the button shows the browser's "can't connect" page.
- **Area context:** right-click an area for instructions and facts that every chat in that area
  receives. They are kept on each server by the `tornos-areas` plugin (below); the app only edits
  them, and saves only to the servers it read them from.

### Server plugins

Copy a folder to `~/.config/opencode/plugins/` on the machine that runs the OpenCode server and
restart the server.

- [`server-plugin/tornos-areas/`](server-plugin/tornos-areas/): keeps each area's instructions
  and facts on the server and adds them to every chat in the area, whichever app started it.
  Area context (0007) needs it; nothing else does.
- [`server-plugin/tornos-search/`](server-plugin/tornos-search/): read-only search inside chats
  (OpenCode's own search only matches titles), as `POST /api/rpc/tornos-search/search`.

### Known issues

- **Remove section** can come back by itself on a server where sections are kept: the next sync
  brings the section back. Undo after Remove leaves the section in place.
- Patches are tested on Windows only; the screenshots come from a Linux test build.

### Moving chats is experimental

An OpenCode chat is tied to the folder it started in. Within one server Tornos uses the server's
own move. To move a chat to **another server**, Tornos **re-creates the chat in the target and
deletes the original**: it exports the chat (and its subagent chats), imports it at the new place,
asks you to confirm, and only then removes the old one. The moved chat gets a note saying where it
came from, so old file paths still make sense to the model. A running chat isn't moved.

It relies on experimental OpenCode server APIs that can change. Don't move a chat you can't afford
to lose without a backup, and try it on an unimportant chat first.

## Install (Windows)

1. Download `tornos-<version>-windows-x64.zip` from
   [Releases](../../releases).
2. Unzip it into a folder of its own, e.g. `C:\Apps\Tornos\`, and run `Tornos.exe`.
3. The build is **unsigned** for now, so Windows SmartScreen warns the first time: More info > Run
   anyway. To check that the zip is the one published here, compare its SHA-256 with the one in the
   release notes: in PowerShell, `Get-FileHash .\tornos-<version>-windows-x64.zip`.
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

The patches are `git format-patch` files: a short series of feature commits on an upstream tag.
To move to a new upstream release, apply them to a checkout of it with `git am --3way`, resolve
what moved, and export again.

`tools/import-series.sh <series-dir> [<upstream-checkout> [<base-ref>]]` refreshes `patches/` from
an exported series (it skips private commits, normalises headers, checks for private markers, and
with a checkout proves the result applies with both `git am` and `git apply`).
`tools/make-branding.py` builds the icon set from a one-colour SVG mark.

## Other OpenCode apps

Tornos is one person's tool for keeping many agent chats on several machines in order. If you
mainly want to run several coding agents side by side, look at
[T3 Code](https://github.com/pingdotgg/t3code). For OpenCode on your phone, see
[WhisperCode](https://github.com/DNGriffin/whispercode).

## Licence

MIT, the same as OpenCode: see [LICENSE](LICENSE). The upstream source is
Copyright (c) 2026 Anomaly; a built Tornos also ships upstream's `LICENSE` and
`THIRD_PARTY_NOTICES.md`. The compass icon belongs to Demiurgos.

