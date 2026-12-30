#!/usr/bin/env bash
# Build the CPU-only TinyASR C API without downloading the upstream model collection.
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
revision=c2e03f26442ab2e4b9e14c3919a85eede2f86d84
out="$root/native/build"
mkdir -p "$out"
work="$(mktemp -d "$out/tinyasr.XXXXXXXX")"
trap 'rm -rf "$work"' EXIT
cd "$work"

if ! command -v rustc >/dev/null; then
    echo "TinyASR requires a Rust 2024 compiler (tested with rustc 1.93)." >&2
    exit 1
fi
git init -q
git remote add origin https://github.com/dkaraush/tinyasr.git
git sparse-checkout init --cone
git sparse-checkout set src include
git fetch --depth=1 --filter=blob:none origin "$revision"
git checkout --detach FETCH_HEAD

# Upstream's Cargo manifest produces a static archive. This revision has no
# external crates, so we can compile its C API directly as a ctypes library.
CARGO_MANIFEST_DIR="$work" rustc src/lib.rs --edition=2024 \
    --crate-name tinyasr --crate-type cdylib --cfg 'feature="std"' --cfg 'feature="c-api"' \
    -C opt-level=3 -C panic=abort -C codegen-units=1 -C strip=debuginfo -o libtinyasr.so
mv LICENSE "$out/TinyASR-LICENSE"
mv libtinyasr.so "$out/"
echo "Built $out/libtinyasr.so"
