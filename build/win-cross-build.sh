#!/usr/bin/env bash
# Cross-compile Tornos for Windows x64 on a Linux machine (x86_64 or aarch64) with Docker:
# cargo-xwin + clang/lld, with the Microsoft CRT and Windows SDK fetched by xwin. Running this
# accepts Microsoft's licence for those files (XWIN_ACCEPT_LICENSE=1); read it first:
# https://go.microsoft.com/fwlink/?LinkId=2086102
#
#   build/prepare-source.sh && build/win-cross-build.sh
#
# Result: $WORK/out/tornos-<version>-windows-x64.zip (unsigned), log in $WORK/win.log.
# Everything runs in throwaway containers; caches stay in $WORK, so later builds are much faster.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")/.." && pwd)
. "$ROOT/build/config.env"

IMG=tornos-win-builder:1
VERSION=${UPSTREAM_TAG#v}-fork.$FORK_REV
ZIP=tornos-$VERSION-windows-x64.zip
[ -d "$WORK/src/packages/desktop" ] || { echo "no source in $WORK/src: run build/prepare-source.sh first" >&2; exit 2; }
mkdir -p "$WORK/out" "$WORK/xwin-cache" "$WORK/target-win" "$WORK/rustup" "$WORK/cargo-home" "$WORK/ghostty"
TOOLCHAIN=$(sed -n 's/^channel *= *"\(.*\)"/\1/p' "$WORK/src/packages/desktop/rust-toolchain.toml")
[ -n "$TOOLCHAIN" ] || { echo "can't read the Rust version from rust-toolchain.toml" >&2; exit 2; }

CAPS=(--pids-limit=4096)
[ -z "$BUILD_MEMORY" ] || CAPS+=(--memory="$BUILD_MEMORY" --memory-swap="$BUILD_MEMORY")
[ -z "$BUILD_CPUS" ] || CAPS+=(--cpus="$BUILD_CPUS")
JOBS=()
[ -z "$BUILD_JOBS" ] || JOBS=(-e CARGO_BUILD_JOBS="$BUILD_JOBS")

# The builder image: Rust's Debian image plus clang, lld and the LLVM tools, under the names
# cargo-xwin looks for. Built once.
if ! docker image inspect "$IMG" >/dev/null 2>&1; then
  docker rm -f tornos-win-setup >/dev/null 2>&1 || true
  docker run --name tornos-win-setup "${CAPS[@]}" -e DEBIAN_MIRROR="$DEBIAN_MIRROR" rust:1-bookworm bash -c '
    set -e
    export DEBIAN_FRONTEND=noninteractive
    if [ -n "$DEBIAN_MIRROR" ]; then
      sed -i -e "s#http://deb.debian.org/debian-security#$DEBIAN_MIRROR/debian-security#g" \
             -e "s#http://deb.debian.org/debian#$DEBIAN_MIRROR/debian#g" /etc/apt/sources.list.d/debian.sources
    fi
    apt-get update -qq -o Acquire::Retries=5
    apt-get install -y -qq -o Acquire::Retries=5 --no-install-recommends clang-16 lld-16 llvm-16 cmake nasm pkg-config zip python3 xz-utils >/dev/null
    for t in clang clang-cl; do ln -sf /usr/bin/clang-16 /usr/local/bin/$t; done
    for t in lld-link ld.lld; do ln -sf /usr/bin/lld-16 /usr/local/bin/$t; done
    for t in llvm-lib llvm-ar llvm-rc llvm-dlltool; do ln -sf /usr/bin/$t-16 /usr/local/bin/$t; done
    apt-get clean
  ' > "$WORK/win-setup.log" 2>&1 || { echo "builder image failed, see $WORK/win-setup.log" >&2; exit 3; }
  docker commit tornos-win-setup "$IMG" >/dev/null
  docker rm tornos-win-setup >/dev/null
fi

run() {
  docker run --rm --name tornos-win-build "${CAPS[@]}" "${JOBS[@]}" \
    -e RUSTUP_HOME=/rustup -e CARGO_HOME=/cargo -e CARGO_TARGET_DIR=/target -e CARGO_TERM_COLOR=never \
    -e CARGO_NET_RETRY=10 -e XWIN_CACHE_DIR=/xwin -e XWIN_ACCEPT_LICENSE=1 \
    -e TOOLCHAIN="$TOOLCHAIN" -e BUILD_PROFILE="$BUILD_PROFILE" -e ZIP="$ZIP" \
    -e OPENCODE_RUNE_BUILD_CHANNEL="$OPENCODE_RUNE_BUILD_CHANNEL" -e OPENCODE_FORK_ID="$OPENCODE_FORK_ID" \
    -e OPENCODE_RUNE_WINDOW_TITLE="$OPENCODE_RUNE_WINDOW_TITLE" -e OPENCODE_RUNE_BUNDLE_ID="$OPENCODE_RUNE_BUNDLE_ID" \
    -e OPENCODE_RUNE_URL_SCHEME="$OPENCODE_RUNE_URL_SCHEME" -e OPENCODE_RUNE_VERSION="$VERSION" \
    -v "$WORK/src:/src" -v "$WORK/cargo-home:/cargo" -v "$WORK/target-win:/target" -v "$WORK/xwin-cache:/xwin" \
    -v "$WORK/rustup:/rustup" -v "$WORK/out:/out" -v "$WORK/ghostty:/g" -v "$ROOT/build:/build:ro" \
    -w /src/packages/desktop "$IMG" bash -c "$1"
}

docker rm -f tornos-win-build >/dev/null 2>&1 || true
PRE='set -e
export PATH=/cargo/bin:/usr/local/cargo/bin:$PATH
rustup toolchain install "$TOOLCHAIN" --profile minimal --component clippy,rustfmt --no-self-update
rustup target add --toolchain "$TOOLCHAIN" x86_64-pc-windows-msvc
command -v cargo-xwin >/dev/null || cargo install --locked cargo-xwin
'

# The terminal crate builds libghostty-vt with Zig, which can't find the MSVC headers on Linux by
# itself: build that library once with ghostty-win.sh and hand it over through GHOSTTY_VT_LIB.
GLIB=$WORK/ghostty/out/lib/ghostty-vt-static.lib
if [ ! -f "$GLIB" ]; then
  # xwin downloads the CRT and SDK the first time cargo-xwin needs them.
  [ -d "$WORK/xwin-cache/xwin" ] || run "$PRE"'cargo xwin cache xwin' > "$WORK/xwin.log" 2>&1 \
    || { echo "fetching the Windows SDK failed, see $WORK/xwin.log" >&2; exit 4; }
  run 'bash /build/ghostty-win.sh' > "$WORK/ghostty.log" 2>&1 || true
  [ -f "$GLIB" ] || { echo "ghostty-vt-static.lib missing, see $WORK/ghostty.log" >&2; exit 4; }
fi

run "$PRE"'
export GHOSTTY_VT_LIB=/g/out/lib/ghostty-vt-static.lib
bash apps/desktop/scripts/set-crate-version.sh "$PWD" "$OPENCODE_RUNE_VERSION"
cargo xwin build --locked -p opencode-desktop --profile "$BUILD_PROFILE" --target x86_64-pc-windows-msvc 2>&1
BIN=/target/x86_64-pc-windows-msvc/$BUILD_PROFILE
S=/out/stage; rm -rf $S; mkdir -p $S
cp $BIN/opencode-desktop.exe $S/Tornos.exe
cp apps/desktop/assets/icon-prod/art-512.png $S/notification-icon.png
cp LICENSE THIRD_PARTY_NOTICES.md $S/
cd $S && rm -f "/out/$ZIP" && zip -qr "/out/$ZIP" .
sha256sum "/out/$ZIP"
' > "$WORK/win.log" 2>&1 || { echo "build failed, see $WORK/win.log" >&2; exit 5; }
tail -1 "$WORK/win.log"
echo "done: $WORK/out/$ZIP"
