# 0006. What a failed section write means, by HTTP status

Status: Accepted (2026-12-19)

## Context

Retrying every failure loops forever on a server that refuses the field; giving up on every failure loses edits made offline.

## Decision

400/422: the server refuses (keep the local sections, stop writing to it). 404: the chat is gone (forget it). 409: id taken (only relevant to imports). Anything else: retry after 30 s. Pending writes are saved, so they survive a restart; one the server already has counts as done.

## Consequences

Offline edits reach the server later; a server without the feature doesn't get hammered.
