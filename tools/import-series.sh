#!/usr/bin/env bash
# Refresh patches/ from an exported desktop series (a folder of `git format-patch` files, as the
# maintainers' private repo writes with its `series.sh export`).
#
#   tools/import-series.sh <series-dir> [<upstream-checkout> [<base-ref>]]
#
# - skips any commit whose subject starts with "Private" (never published)
# - renumbers "[PATCH n/m]" to the published count
# - replaces the author line and drops internal "Patches:" bookkeeping from the commit message
# - refuses to continue if a patch matches a regex in tools/.private-markers (git-ignored)
# - with <upstream-checkout> (a git checkout of upstream; <base-ref> is the upstream tag, default HEAD), applies
#   the result with `git am` in a temporary worktree to prove it applies cleanly
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
src=$(cd "${1:?usage: import-series.sh <series-dir> [<upstream-checkout>]}" && pwd)
# Markers that must never appear in published patches: one extended regex in tools/.private-markers
# (git-ignored, kept by the maintainers; it lists the private hosts, names and features).
MARKERS="$ROOT/tools/.private-markers"
[ -f "$MARKERS" ] || echo "note: no tools/.private-markers, so the private-marker check is skipped" >&2

keep=()
for f in "$src"/*.patch; do
  grep -m1 '^Subject:' "$f" | grep -qi '^Subject: \[PATCH [^]]*\] *Private' || keep+=("$f")
done
n=${#keep[@]}
rm -f "$ROOT"/patches/*.patch
i=0
for f in "${keep[@]}"; do
  i=$((i+1)); out="$ROOT/patches/$(basename "$f")"; out="${out%/*}/$(printf %04d "$i")-$(basename "$f" | sed 's/^[0-9]*-//')"
  awk -v n="$n" -v i="$i" '
    !body && /^From: /       { print "From: Tornos <tornos@users.noreply.github.com>"; next }
    !body && /^Subject: /    { sub(/\[PATCH [0-9]+\/[0-9]+\]/, "[PATCH " i "/" n "]") }
    !body && /^Patches: /    { next }
    /^diff --git /           { body = 1 }
    { print }' "$f" > "$out"
done
echo "patches/: $n"
if [ -f "$MARKERS" ] && grep -inE -f "$MARKERS" "$ROOT"/patches/*.patch | head -5 | grep .; then
  echo "private marker found in patches (above); fix before publishing" >&2; exit 1
fi
if [ -n "${2:-}" ]; then
  up=$(cd "$2" && pwd); wt=$(mktemp -d)
  git -C "$up" worktree add -q --detach "$wt" "${3:-HEAD}"
  trap 'git -C "$up" worktree remove --force "$wt"' EXIT
  git -C "$wt" -c user.name=tornos -c user.email=tornos@localhost am --3way "$ROOT"/patches/*.patch >/dev/null
  echo "ok: $n patches apply with git am; and with git apply:"
  git -C "$wt" reset -q --hard HEAD~"$n"
  for p in "$ROOT"/patches/*.patch; do git -C "$wt" apply --whitespace=nowarn "$p"; done && echo "ok: git apply"
fi
