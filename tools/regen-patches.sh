#!/usr/bin/env bash
# Rebuild patches/*.patch from their generators against a clean upstream checkout.
#
#   tools/regen-patches.sh <upstream-checkout> [<ref>]
#
# <upstream-checkout> is a clean git checkout of upstream that contains at least packages/desktop;
# <ref> is the upstream tag to start from (see UPSTREAM_TAG in build/config.env; default: HEAD). Each step applies one patch's source,
# commits it on a throwaway branch and writes the diff to patches/. Three small patches (0001,
# 0002, 0005) have no generator: the patch file itself is the source and is re-applied as it is.
# Every generator checks that its anchors match exactly once, so a moved upstream line stops the
# run instead of patching the wrong place.
set -euo pipefail
UP=$(cd "${1:?usage: regen-patches.sh <upstream-checkout>}" && pwd)
ROOT=$(cd "$(dirname "$0")/.." && pwd)
G=(git -C "$UP" -c user.name=tornos -c user.email=tornos@localhost -c commit.gpgsign=false)

[ -z "$("${G[@]}" status --porcelain)" ] || { echo "upstream checkout is not clean: $UP" >&2; exit 1; }
"${G[@]}" checkout -q -B tornos-regen "${2:-HEAD}"

STEPS=(
  "0001-sidebar-group-by-project-server-date:"
  "0002-disable-auto-update:"
  "0003-sidebar-nested-areas:apply-0003-areas.py"
  "0004-sidebar-move-project-to-area:apply-0004-move-area.py"
  "0005-fork-own-data-folder:"
  "0006-tornos-branding:apply-0006-rebrand.py"
  "0007-sidebar-settings-button:apply-0007-sidebar-settings.py"
  "0008-area-new-project:apply-0008-new-project.py"
  "0009-message-finished-time:apply-0009-message-time.py"
  "0010-message-time-zone:apply-0010-message-zone.py"
  "0011-nested-sections:apply-0011-nested-sections.py"
  "0012-section-move-to:apply-0012-section-move-to.py"
  "0013-sections-in-servers:apply-0013-sections-in-servers.py"
  "0014-move-chat:apply-0014-move-chat.py"
  "0015-manual-options-on-top:apply-0015-manual-options.py"
  "0016-drag-chat-onto-project:apply-0016-drag-chat.py"
  "0017-sections-drag-new-session:apply-0017-sections-drag.py"
  "0018-drag-order:apply-0018-drag-order.py"
  "0019-safe-drag:apply-0019-safe-drag.py"
)

for step in "${STEPS[@]}"; do
  name=${step%%:*}; gen=${step#*:}
  if [ -n "$gen" ]; then
    (cd "$UP" && python3 "$ROOT/tools/$gen" >/dev/null)
  else
    "${G[@]}" apply "$ROOT/patches/$name.patch"
  fi
  "${G[@]}" add -A
  "${G[@]}" commit -q -m "$name"
  "${G[@]}" diff --no-color HEAD~1 HEAD > "$ROOT/patches/$name.patch.new"
  mv "$ROOT/patches/$name.patch.new" "$ROOT/patches/$name.patch"
  echo "ok $name"
done
