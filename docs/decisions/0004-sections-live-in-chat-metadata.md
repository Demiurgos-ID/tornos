# 0004. Sections and manual order are kept in each chat's metadata on its server

Status: Accepted (2026-12-19)

## Context

Sections (groups of chats inside a project) and hand-placed order were first kept on each device, so a phone and a PC disagreed and agents couldn't file chats.

## Decision

Each chat's stock `metadata.tornos` holds `{section, sectionOrder, position}`. A section exists while at least one chat names it. No server change; other keys inside `metadata.tornos` are kept on every write.

## Consequences

Every device and script on that server sees the same sections. OpenCode has no place for data about a section itself, so a section's place among its siblings is derived from its chats (see the sync rules), and reordering writes several chats (see O(N) writes).
