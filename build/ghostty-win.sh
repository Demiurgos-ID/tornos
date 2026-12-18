#!/usr/bin/env bash
# Runs inside the builder container (started by win-cross-build.sh): builds libghostty-vt for
# x86_64-windows-msvc with Zig, pointing Zig at the MSVC CRT and Windows SDK that xwin downloaded
# (/xwin) through --libc. Same zig-build options as crates/terminal/build.rs. Zig and the Ghostty
# sources are pinned and sha256-checked.
# Output: /g/out/lib/ghostty-vt-static.lib
set -euo pipefail
cd /g
ZV=0.17.0
case "$(uname -m)" in
  x86_64) ZA=x86_64; ZSUM=1cbe9df9f27e6b78d14ccbca43b6703a404ef79ef1c463de901d7f088d4e2026 ;;
  aarch64 | arm64) ZA=aarch64; ZSUM=9e8d11661d4ae3bd57702a3832781e23ad151dde5798e16a5ccd503f65234ff8 ;;
  *) echo "unsupported build machine: $(uname -m)" >&2; exit 1 ;;
esac
ZD=zig-$ZA-linux-$ZV
if [ ! -x $ZD/zig ]; then
  curl -fsSL --retry 5 -o zig.tar.xz https://ziglang.org/download/$ZV/$ZD.tar.xz
  echo "$ZSUM  zig.tar.xz" | sha256sum -c -
  tar -xJf zig.tar.xz && rm zig.tar.xz
fi
if [ ! -f src/build.zig ]; then
  curl -fsSL --retry 5 -o ghostty.tar.gz https://tip.files.ghostty.org/83fb95624b0439ee660c2679b43b38c8b63769cd/libghostty-vt-source.tar.gz
  echo "ed57ae9b95581c88f2614e976c1d3f146c02d443a3c26139200eb9de6e645eb4  ghostty.tar.gz" | sha256sum -c -
  mkdir -p src && tar -xzf ghostty.tar.gz -C src --strip-components=1 && rm ghostty.tar.gz
fi
X=/xwin/xwin
[ -d $X/crt/include ] || { echo "no Windows SDK in $X" >&2; exit 1; }
cat > msvc-libc.txt <<EOF
include_dir=$X/sdk/include/ucrt
sys_include_dir=$X/crt/include
crt_dir=$X/sdk/lib/ucrt/x86_64
msvc_lib_dir=$X/crt/lib/x86_64
kernel32_lib_dir=$X/sdk/lib/um/x86_64
cc_dir=$(dirname "$(gcc -print-libgcc-file-name)")
darwin_sdk_dir=
EOF
# translate-c (Aro) gets no --libc from the Ghostty build: give it the same Windows headers through
# the standard include variables, and, in this local build copy only, our libc file when it
# translates for windows-msvc (idempotent).
export CPATH="$X/sdk/include/ucrt:$X/crt/include:$X/sdk/include/um:$X/sdk/include/shared"
export C_INCLUDE_PATH="$CPATH"
TR=$(ls -d src/zig-pkg/translate_c-*/build/Translator.zig)
if ! grep -q "Tornos cross-build" "$TR"; then
  python3 - "$TR" <<"PY"
import sys
p = sys.argv[1]
s = open(p).read()
old = """    if (options.libc_file) |libc_file| {
        run.addPrefixedFileArg("--libc=", libc_file);
    }
"""
new = """    if (options.libc_file) |libc_file| {
        run.addPrefixedFileArg("--libc=", libc_file);
    } else if (options.target.result.os.tag == .windows and options.target.result.abi == .msvc) {
        run.addArg("--libc=/g/msvc-libc.txt"); // Tornos cross-build: MSVC CRT + Windows SDK from xwin
    }
"""
assert s.count(old) == 1, "Translator.zig anchor not found"
open(p, "w").write(s.replace(old, new))
PY
fi
cd src
rm -rf /g/out
for i in 1 2 3; do
  ZIG_GLOBAL_CACHE_DIR=/g/zig-global-cache ../$ZD/zig build -Demit-lib-vt=true -Doptimize=ReleaseFast -Dsimd=true \
    -Dtarget=x86_64-windows-msvc -Dcpu=baseline -Dversion-string=1.4.0-main+83fb956 -Dapp-runtime=none \
    -Demit-xcframework=false -Demit-themes=false --libc /g/msvc-libc.txt --prefix /g/out --cache-dir /g/zig-cache && break
  echo "zig build retry $i"
done
ls -la /g/out/lib
