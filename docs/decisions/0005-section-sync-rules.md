# 0005. Section sync rules

Status: Accepted (2026-12-19)

## Context

Several devices and scripts write the same tags; the rules must give the same result everywhere without a coordinator.

## Decision

A section's place = the lowest `sectionOrder` among its chats. Names are trimmed and compared case-insensitively. A section with no chats doesn't exist. Subagent chats are never written. Last write wins. On a device's first upload it fills in only chats the server has no section for, and it counts as done only once the chat list has settled (every sectioned chat present, or 60 s).

## Consequences

Simple and coordinator-free; a conflicting edit from two devices at once ends with one of them, not a merge. A partly loaded list can't wipe sections.
