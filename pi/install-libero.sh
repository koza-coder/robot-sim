#!/bin/bash
# install-libero.sh (Claude 2026-12-26): LIBERO on a Raspberry Pi 5, after or without pi/install.sh. Everything stays in this folder: LIBERO/, vla-eval/, .venv/, libero-config/. About 3.4 GB with pro, more while installing.
# usage: bash pi/install-libero.sh [pro]     pro = also LIBERO-PRO (0.65 GB more). Run again = continues.
set -euo pipefail
R=$(cd "$(dirname "$0")/.." && pwd); cd "$R"
fail() { echo "FAILED install-libero: $*"; exit 1; }
[ "$(uname -m)" = aarch64 ] || fail "this package is for 64-bit ARM"
need=(); for p in libprotobuf32t64 libzmq5 libgomp1 libegl1 libgl1 curl; do dpkg -s $p > /dev/null 2>&1 || need+=($p); done
[ ${#need[@]} = 0 ] || fail "system packages missing. Run: sudo apt install ${need[*]}"
. pi/uv.sh
src() { # folder, address, path inside the archive
  [ -f "$1/SOURCE-OK.txt" ] && return; rm -rf src-tmp; mkdir -p src-tmp; echo "downloading $1"; curl -fsSL "$2" | tar -xz -C src-tmp --strip-components=1
  rm -rf "$1"; mkdir -p "$1"; mv src-tmp/$3 "$1/"; echo "$2" > "$1/SOURCE-OK.txt"; rm -rf src-tmp; }
src LIBERO https://codeload.github.com/Lifelong-Robot-Learning/LIBERO/tar.gz/8f1084e3132a39270c3a13ebe37270a43ece2a01 libero
src vla-eval https://codeload.github.com/VinRobotics/vla.cpp/tar.gz/1012c05 eval
[ -x .venv/bin/python ] || "$UV" venv .venv --python 3.10
"$UV" pip install --python .venv/bin/python --no-deps -r pi/requirements-libero-pi.txt
mkdir -p libero-config LIBERO/libero/datasets; L=$R/LIBERO/libero/libero
printf 'assets: %s/assets\nbddl_files: %s/bddl_files\nbenchmark_root: %s\ndatasets: %s/LIBERO/libero/datasets\ninit_states: %s/init_files\n' "$L" "$L" "$L" "$R" "$L" > libero-config/config.yaml
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl PYTHONPATH=$R/LIBERO
LIBERO_CONFIG_PATH=$R/libero-config .venv/bin/python setup/render_test.py 2>&1 | grep -E 'RENDER|Error' | tee render.txt; grep -q RENDER-OK render.txt || fail "test picture"; rm render.txt
[ "${1:-}" != pro ] || .venv/bin/python setup/setup_libero_pro.py 2>&1 | grep -E '^(source|task files|test picture|downloading|ALL OK|FAILED)|Error' | sed 's/ALL OK.*/LIBERO-PRO OK/'
rm -rf uv-cache; echo "ALL OK. Next: bash pi/run-libero.sh object 0"
