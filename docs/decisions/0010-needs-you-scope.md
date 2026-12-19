# 0010. What Needs you lists

Status: Accepted (2026-12-19)

## Context

The taskbar badge counts chats that need attention; a separate list that counted differently would confuse.

## Decision

Needs you uses the same scan as the taskbar badge: waiting on you (permission or question), failed, and finished but not opened. The sidebar's blue unread dots are upstream's and stay separate.

## Consequences

The number on the bell and the taskbar match.
