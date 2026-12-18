#!/usr/bin/env bash
# Fetch the upstream release and turn it into Tornos source: apply patches/*.patch in order, then
# put the icon set from branding/icon-prod over upstream's icons.
#
#   build/prepare-source.sh            -> $WORK/src (default ~/tornos-build/src)
#
# Needs git. Only packages/desktop is downloaded.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
. "$ROOT/build/config.env"

SRC=$WORK/src
mkdir -p "$WORK"
rm -rf "$SRC"
git clone --quiet --depth 1 --branch "$UPSTREAM_TAG" --filter=blob:none --sparse "$UPSTREAM_REPO" "$SRC"
git -C "$SRC" sparse-checkout set --no-cone /.gitignore /.github/release/ /packages/desktop/

for p in "$ROOT"/patches/*.patch; do
  git -C "$SRC" apply --whitespace=nowarn "$p" || { echo "patch does not apply: $(basename "$p")" >&2; exit 1; }
  echo "applied $(basename "$p")"
done

for dst in icon-prod icon-dev; do
  cp -f "$ROOT"/branding/icon-prod/* "$SRC/packages/desktop/apps/desktop/assets/$dst/"
done
echo "source ready: $SRC (upstream $UPSTREAM_TAG + $(ls "$ROOT"/patches/*.patch | wc -l) patches)"
