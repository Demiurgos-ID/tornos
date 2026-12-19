# 0007. Moving a chat between projects and servers

Status: Accepted (2026-12-19)

## Context

An OpenCode chat is tied to the folder it started in. Users want to refile chats, also onto another server.

## Decision

Same server: the server's own move (same chat, nothing copied or deleted; subagent chats follow). Another server: export the chat and its subagent chats, import them all on the target (if one fails, remove what this attempt imported), use new ids only when the import answers 409, confirm the final chat with a GET on the target, and only then delete the original. Either way the chat gets a standing note (`tornos-moved`) saying where its old paths pointed. At most 3 moves run at once.

## Consequences

A failed cross-server move leaves the original untouched. The moved chat's files are not moved. Relies on experimental server APIs.
