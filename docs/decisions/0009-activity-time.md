# 0009. A chat's last activity is when it last ran, not when it was updated

Status: Accepted (2026-12-19)

## Context

`time.updated` also changes when only a chat's title or section changes, so filing a chat lifted it to the top.

## Decision

Sort and show chats by the latest of the last run's start (`busy`), its end (`idle`) and the chat's creation.

## Consequences

Filing, renaming or reordering a chat doesn't reorder the list.
