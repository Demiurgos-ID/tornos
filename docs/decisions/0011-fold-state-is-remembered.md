# 0011. Folded headers are remembered

Status: Accepted (2026-12-19)

## Context

Folded servers, areas, projects and sections opened again after a restart, a new window, or when a second server appeared (an area's fold id gains its server then).

## Decision

The desktop saves the folded set; an area folded in one form (one server shown, or several) counts as folded in the other.

## Consequences

The sidebar comes back as it was left. Folding an area while servers show separately folds it on that server only.
