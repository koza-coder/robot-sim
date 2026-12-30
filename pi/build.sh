#!/bin/bash
# build.sh (Claude 2026-12-26): builds server/vla-server for the processor of this machine. Same sources as build/build-windows.sh plus llama.cpp-arm-f16.patch
# (16-bit weights 2x faster on ARM). Needs: sudo apt install g++ cmake ninja-build git libprotobuf-dev protobuf-compiler libzmq3-dev cppzmq-dev
# usage: bash pi/build.sh [WORK_DIR]
set -euo pipefail
R=$(cd "$(dirname "$0")/.." && pwd); mkdir -p "${1:-work}" "$R/server"; W=$(cd "${1:-work}" && pwd)
co() { [ -d "$W/$1" ] || { git init -q "$W/$1"; git -C "$W/$1" fetch -q --depth 1 "$2" "$3"; git -C "$W/$1" checkout -q FETCH_HEAD; }; }
if [ ! -f "$W/patched" ]; then
  co llama.cpp https://github.com/koza-coder/llama.cpp-directx12.git d5809a4a9849894066e1a1f5b8655c5013581686
  co vla.cpp https://github.com/VinRobotics/vla.cpp.git ed9d038e9d27c08ba2c6881085c68c931b8ec4ff
  git -C "$W/llama.cpp" apply "$R/pi/llama.cpp-arm-f16.patch"; git -C "$W/vla.cpp" apply "$R/build/vla.cpp-ed9d038e9-dx12.patch"
  curl -fsL -o "$W/vla.cpp/src/serving/stb_image.h" https://raw.githubusercontent.com/koza-coder/llama.cpp-directx12/v0.8.1/vendor/stb/stb_image.h
  echo "dfc2aadda6295f67f677587773f25e5bf8c8ad427ed0db7c518525c91e72e020  $W/vla.cpp/src/serving/stb_image.h" | sha256sum -c -
  touch "$W/patched"
if ! git -C "$W/vla.cpp" apply --reverse --check "$R/build/contrastflow.patch" 2>/dev/null; then
  git -C "$W/vla.cpp" apply "$R/build/contrastflow.patch"
fi
fi
cmake -G Ninja -S "$W/vla.cpp" -B "$W/b" -DCMAKE_BUILD_TYPE=Release -DFETCHCONTENT_SOURCE_DIR_LLAMA="$W/llama.cpp" -DFETCHCONTENT_FULLY_DISCONNECTED=ON -DVLA_LLAMA_TAG=v1.0.0 \
  -DVLA_COMPILED=OFF -DVLA_BUILD_SERVER=ON -DVLA_SPM=OFF -DLLAMA_CURL=OFF -DBUILD_SHARED_LIBS=OFF -DGGML_NATIVE=ON
cmake --build "$W/b" -j"${JOBS:-3}" --target vla-server
strip -o "$R/server/vla-server" "$(find "$W/b" -name vla-server -type f | head -1)"; sha256sum "$R/server/vla-server"
