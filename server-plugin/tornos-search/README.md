# tornos-search

A small, read-only OpenCode **server plugin** that searches inside chats: titles, your prompts,
the assistant's text replies and compaction summaries. OpenCode's own search only matches titles.

It adds one RPC: `POST /api/rpc/tornos-search/search` with `{"input":{"query":"...","limit":40}}`.
It returns, per matching top-level chat, its id, title, project, directory, last update and a short
snippet around the first hit. All words of the query must match (case-insensitive).

## Install

1. Copy this folder (`server.js`, `package.json`) to `~/.config/opencode/plugins/tornos-search/`
   on the machine that runs the OpenCode server.
2. Restart the OpenCode server. Plugins in that folder load automatically.

## Notes

- It opens the server's SQLite database (`$XDG_DATA_HOME/opencode/opencode.db`, default
  `~/.local/share/opencode/opencode.db`) **read-only** and never writes. A different path can be
  given as the plugin option `database`.
- It uses `bun:sqlite`, or `node:sqlite` where Bun isn't available.
- Results come only from that server's own database; nothing is sent anywhere else.
- It relies on OpenCode v2's database layout (`session_v2`, `session_message`, `session_part`),
  which is not a stable API and may change between releases.
- The server's normal authentication applies to the RPC.
