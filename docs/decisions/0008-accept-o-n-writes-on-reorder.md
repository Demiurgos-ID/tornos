# 0008. Reordering a section writes every chat whose value changes

Status: Accepted (2026-12-19)

## Context

Because a section's place is derived from its chats, moving a section rewrites the `sectionOrder` of the chats in the sections that shift.

## Decision

Accept it. Only chats whose stored value actually changes are written; a reorder is a few dozen requests at most for current projects. Revisit if a project gets more than about 50 chats in sections.

## Consequences

Simple and correct; a reorder can take a second or two on a slow link.
