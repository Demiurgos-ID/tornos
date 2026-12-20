# 0001. The fork is a short series of feature commits on upstream releases

Status: Accepted (2026-12-19)

## Context

Tornos changes the OpenCode desktop app in many places. It started as numbered patches with a generator script each; by its 26th private build there were 35 of them, and rebasing onto a new upstream release meant re-running and fixing every generator.

## Decision

Keep the fork as a handful of feature commits on top of an upstream release tag (identity, sidebar, message times, sections and moves, sections on the server). Fixes are folded into their feature commit (`git commit --fixup`, `git rebase --autosquash`). The commits are exported as `git format-patch` files.

## Consequences

A new upstream release is one `git rebase`, conflicts shown per feature. History inside a feature is lost. Every export is checked by applying it to clean upstream and comparing trees.
