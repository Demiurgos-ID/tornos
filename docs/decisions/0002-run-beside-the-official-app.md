# 0002. Tornos runs beside the official app

Status: Accepted (2026-12-19)

## Context

People keep the official OpenCode app installed. Two apps sharing one data folder, taskbar identity or URL scheme would overwrite each other's settings, and the official auto-updater would replace Tornos with the official app.

## Decision

Tornos has its own data folder (`rune-opencode.tornos`), app id (`demiurgos.tornos`), URL scheme (`tornos://`), window title and icon. Upstream auto-update is off; Tornos is updated by installing a new Tornos release.

## Consequences

Both apps run side by side against the same servers; chats live on the servers, so nothing is lost by switching. Tornos users must update Tornos themselves (or with the Tornos updater).
