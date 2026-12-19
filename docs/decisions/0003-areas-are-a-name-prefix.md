# 0003. Areas are a project-name prefix

Status: Accepted (2026-12-19)

## Context

Projects need grouping above the project level (work, personal, a client). OpenCode servers have no such concept, and Tornos shouldn't need a modified server.

## Decision

An area is the part of a project's name before ` › ` (or ` / `): `Area › Project`. Move to area renames the project; its folder and chats stay where they are.

## Consequences

Works with any OpenCode server and every client shows the same areas. Renaming an area renames its projects. Other OpenCode apps just show the full name.
