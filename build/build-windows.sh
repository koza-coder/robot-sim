#!/bin/bash
# build-windows.sh: cross-builds server/vla-server.exe (Windows x64) on Debian Linux. The exe uses the ggml DLLs of the
# llama.cpp-directx12 release zip (ggml.dll, ggml-base.dll, ggml-d3d12.dll, cpu\ggml-cpu-*.dll), which the robot-sim release zip ships in server\.
# Sources: koza-coder/llama.cpp-directx12 tag v0.14.0 (commit b33f9d74f), vla.cpp ed9d038e9 (v1.0.0 + 20 days) + vla.cpp-ed9d038e9-dx12.patch + edit_zmq.py
#          (static libzmq), stb_image.h (public domain, from the v0.8.1 tag: newer tags no longer ship vendor/stb), protobuf 3.21.12, libzmq 4.3.5, cppzmq 4.10.0 (pinned by SHA-256).
# Needs:   apt install g++-mingw-w64-x86-64-posix g++ cmake ninja-build git curl python3
# Usage:   bash build/build-windows.sh [WORK_DIR]      (default ./work)  ->  WORK_DIR/out/vla-server.exe
set -e
S=$(cd "$(dirname "$0")" && pwd); mkdir -p "${1:-work}"; W=$(cd "${1:-work}" && pwd)
D=$W/dl; P=$W/prefix-win; H=$W/prefix-host; J=${JOBS:-$(nproc)}
mkdir -p $D $P $H $W/src $W/out
CL=""; command -v ccache >/dev/null && CL="-DCMAKE_C_COMPILER_LAUNCHER=ccache -DCMAKE_CXX_COMPILER_LAUNCHER=ccache"
get() { [ -f "$D/$2" ] || curl -sL --fail -o "$D/$2" "$1"; echo "$3  $D/$2" | sha256sum -c --quiet - || { echo "FAILED: $2 hash"; exit 1; }; }
co() { [ -d "$W/src/$1" ] || { git init -q "$W/src/$1"; git -C "$W/src/$1" fetch -q --depth 1 "$2" "$3"; git -C "$W/src/$1" checkout -q FETCH_HEAD; }; }

# 1 sources at pinned commits + patches
L=$W/src/llama.cpp; V=$W/src/vla.cpp
co llama.cpp https://github.com/koza-coder/llama.cpp-directx12.git b33f9d74ff939293cba1040e0bad759e27857bff
TC=$L/cmake/x86_64-w64-mingw32.cmake
if [ ! -f $V/.patched ]; then co vla.cpp https://github.com/VinRobotics/vla.cpp.git ed9d038e9d27c08ba2c6881085c68c931b8ec4ff
  git -C $V apply $S/vla.cpp-ed9d038e9-dx12.patch; python3 $S/edit_zmq.py $V $P
  get https://raw.githubusercontent.com/koza-coder/llama.cpp-directx12/v0.8.1/vendor/stb/stb_image.h stb_image.h dfc2aadda6295f67f677587773f25e5bf8c8ad427ed0db7c518525c91e72e020
  cp $D/stb_image.h $V/src/serving/stb_image.h; touch $V/.patched; fi
if ! git -C "$V" apply --reverse --check "$S/contrastflow.patch" 2>/dev/null; then
  git -C "$V" apply "$S/contrastflow.patch"
fi

# 2 dependencies (pinned tarballs), built with the same toolchain as the DLLs
get https://github.com/protocolbuffers/protobuf/releases/download/v21.12/protobuf-cpp-3.21.12.tar.gz protobuf-cpp-3.21.12.tar.gz 4eab9b524aa5913c6fffb20b2a8abf5ef7f95a80bc0701f3a6dbb4c607f73460
get https://github.com/zeromq/libzmq/releases/download/v4.3.5/zeromq-4.3.5.tar.gz zeromq-4.3.5.tar.gz 6653ef5910f17954861fe72332e68b03ca6e4d9c7160eb3a8de5a5a913bfab43
get https://github.com/zeromq/cppzmq/archive/refs/tags/v4.10.0.tar.gz cppzmq-4.10.0.tar.gz c81c81bba8a7644c84932225f018b5088743a22999c6d82a2b5f5cd1e6942b74
for t in protobuf-cpp-3.21.12 zeromq-4.3.5 cppzmq-4.10.0; do tar -xzf $D/$t.tar.gz -C $W/src; done
PB=$W/src/protobuf-3.21.12
[ -x $H/bin/protoc ] || { cmake -G Ninja -S $PB -B $W/b-protoc-host -DCMAKE_BUILD_TYPE=Release -Dprotobuf_BUILD_TESTS=OFF $CL
  cmake --build $W/b-protoc-host -j$J --target protoc; mkdir -p $H/bin; cp $W/b-protoc-host/protoc $H/bin/; }
[ -f $P/lib/libprotobuf.a ] || { cmake -G Ninja -S $PB -B $W/b-protobuf-win -DCMAKE_TOOLCHAIN_FILE=$TC -DCMAKE_BUILD_TYPE=Release -Dprotobuf_BUILD_TESTS=OFF \
  -Dprotobuf_BUILD_PROTOC_BINARIES=OFF -Dprotobuf_BUILD_SHARED_LIBS=OFF -Dprotobuf_WITH_ZLIB=OFF -DCMAKE_INSTALL_PREFIX=$P $CL
  cmake --build $W/b-protobuf-win -j$J; cmake --install $W/b-protobuf-win; }
[ -f $P/lib/libzmq.a ] || { cmake -G Ninja -S $W/src/zeromq-4.3.5 -B $W/b-zmq-win -DCMAKE_TOOLCHAIN_FILE=$TC -DCMAKE_BUILD_TYPE=Release \
  -DCMAKE_SYSTEM_VERSION=10.0 -DZMQ_HAVE_IPC=0 -DBUILD_SHARED=OFF -DBUILD_STATIC=ON -DBUILD_TESTS=OFF -DZMQ_BUILD_TESTS=OFF -DWITH_PERF_TOOL=OFF \
  -DENABLE_CURVE=OFF -DWITH_LIBSODIUM=OFF -DENABLE_DRAFTS=OFF -DCMAKE_INSTALL_PREFIX=$P $CL
  cmake --build $W/b-zmq-win -j$J; cmake --install $W/b-zmq-win; }
cp $W/src/cppzmq-4.10.0/zmq.hpp $W/src/cppzmq-4.10.0/zmq_addon.hpp $P/include/

# 3 vla-server.exe
B=$W/build-server
[ -f $B/build.ninja ] || cmake -G Ninja -S $V -B $B -DCMAKE_TOOLCHAIN_FILE=$TC \
  -DCMAKE_BUILD_TYPE=Release -DFETCHCONTENT_SOURCE_DIR_LLAMA=$L -DFETCHCONTENT_FULLY_DISCONNECTED=ON -DVLA_LLAMA_TAG=v1.0.0 -DVLA_COMPILED=OFF \
  -DBUILD_SHARED_LIBS=ON -DGGML_BACKEND_DL=ON -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF -DLLAMA_CURL=OFF -DVLA_BUILD_SERVER=ON -DVLA_SPM=OFF \
  -DGGML_D3D12=ON -DGGML_D3D11=OFF -DGGML_OPENGL=OFF \
  -DProtobuf_INCLUDE_DIR=$P/include -DProtobuf_LIBRARY=$P/lib/libprotobuf.a -DProtobuf_LITE_LIBRARY=$P/lib/libprotobuf-lite.a \
  -DProtobuf_PROTOC_EXECUTABLE=$H/bin/protoc -DCPPZMQ_INCLUDE_DIR=$P/include \
  -DCMAKE_EXE_LINKER_FLAGS="-static -static-libgcc -static-libstdc++" \
  -DCMAKE_SHARED_LINKER_FLAGS="-static -static-libgcc -static-libstdc++ -Wl,--exclude-libs,ALL" \
  -DCMAKE_MODULE_LINKER_FLAGS="-static -static-libgcc -static-libstdc++ -Wl,--exclude-libs,ALL" $CL
cmake --build $B -j$J --target vla-server
X=$(find $B -name vla-server.exe | head -1); [ -f "$X" ] || { echo "FAILED: no vla-server.exe"; exit 1; }
cp $X $W/out/vla-server.exe; sha256sum $W/out/vla-server.exe; echo "BUILD-DONE $W/out/vla-server.exe"
