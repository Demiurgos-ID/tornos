# tornos-areas

An OpenCode **server plugin** that gives every chat in an Area the same context: instructions (how
to work there) and facts (names, conventions, corrections). An Area is the part of a project's
name before `›`, so "Month-end › December close" is in "Month-end".

The context loads on the server, before each request to the model, so it reaches chats started
from the desktop, the phone or any other client. Nothing is written into project folders and no
OpenCode source changes.

## Files

Per area, on the box that runs the server, outside every git repo:

```
<data>/opencode/tornos/areas/<area-slug>/instructions.md
                                         facts.md
                                         settings.json
                                         history/<time>-<file>.md   previous versions
```

`<data>` is `$XDG_DATA_HOME`, else `~/.local/share`. The plugin option `dir` sets the areas folder.

## RPC

The desktop's Area context page uses these; the server's normal authentication applies.

```
POST /api/rpc/tornos-areas/list?directory=<any project folder>  {"input":{}}
POST /api/rpc/tornos-areas/get?directory=…                     {"input":{"area":"Month-end"}}
POST /api/rpc/tornos-areas/put?directory=…                     {"input":{"area":"Month-end","instructions":"…","facts":"…"}}
```

## Install

1. Copy this folder to `~/.config/opencode/plugins/tornos-areas/` on the machine that runs the
   OpenCode server.
2. Restart the OpenCode server.

## Notes

- It reads project names from the server's database read-only.
- It relies on OpenCode v2's plugin hooks and database layout, which aren't a stable API.
- Tests: `node --test slug.test.mjs`.
