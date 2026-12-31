#!/usr/bin/env bash
# Builds the TinyASR C library as libtinyasr.so and downloads its Arabic model into tinyasr/build/.
# Needs git, cargo (Rust), a C compiler and curl. Safe to re-run: finished steps are skipped.
set -euo pipefail
cd "$(dirname "$0")"
LIB_REV=c2e03f26442ab2e4b9e14c3919a85eede2f86d84      # github.com/dkaraush/tinyasr, library version 10
MODEL_REV=0b8ad96c026b90e3d47e20fa2b3d7b0c87a68239    # huggingface.co/TelegramMessenger/TinyASR
mkdir -p build && cd build

[ -d src ] || git clone -q https://github.com/dkaraush/tinyasr.git src
git -C src checkout -q "$LIB_REV"
# A rustc built against a different LLVM (e.g. Nix's) fails on the AVX-512 VNNI intrinsics; rustup's toolchain works.
if command -v rustup >/dev/null; then export RUSTC="$(rustup which rustc)"; CARGO="$(rustup which cargo)"; else CARGO=cargo; fi
(cd src && "$CARGO" build --release --features c-api)
cc -shared -o libtinyasr.so -Wl,--whole-archive src/target/release/libtinyasr.a -Wl,--no-whole-archive -lm -lpthread -ldl

for f in ar.tzf silero_vad.onnx; do
  [ -f "$f" ] && continue
  curl -fsSL "https://huggingface.co/TelegramMessenger/TinyASR/resolve/$MODEL_REV/models/$f.gz" | gunzip > "$f.part"
  mv "$f.part" "$f"
done
echo "Ready: $(pwd)/libtinyasr.so, ar.tzf, silero_vad.onnx"
