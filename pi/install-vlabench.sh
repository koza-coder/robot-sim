#!/bin/bash
# install-vlabench.sh (Claude 2026-12-26): VLABench (Franka arm at a table) on a Raspberry Pi 5 with 8 GB. Does not need the other install scripts. Everything stays in this folder: vlabench-sim/. Run again = continues.
# usage: bash pi/install-vlabench.sh     Installs the objects of three tasks: cards, flowers, fruit. Pictures and shapes are simplified: with the original ones a scene does not fit into 8 GB.
set -euo pipefail
R=$(cd "$(dirname "$0")/.." && pwd); cd "$R"
fail() { echo "FAILED install-vlabench: $*"; exit 1; }
[ "$(uname -m)" = aarch64 ] || fail "this package is for 64-bit ARM"
need=(); for p in libprotobuf32t64 libzmq5 libgomp1 libegl1 libgl1 curl; do dpkg -s $p > /dev/null 2>&1 || need+=($p); done
[ ${#need[@]} = 0 ] || fail "system packages missing. Run: sudo apt install ${need[*]}"
. pi/uv.sh
B=$R/vlabench-sim; PY=$B/.venv/bin/python; S=$B/src/VLABench; mkdir -p "$B"
if [ ! -f "$B/src/SOURCE-OK.txt" ]; then a=https://codeload.github.com/OpenMOSS/VLABench/tar.gz/cf588fe60c0c7282174fe979f5913170cfe69017; echo "downloading VLABench"; rm -rf "$B/src"; mkdir -p "$B/src"; curl -fsSL $a | tar -xz -C "$B/src" --strip-components=1
  # the physics memory (5000 MB) and the shadow pictures (8192 pixels) of the original are far too large for the Pi
  sed -i 's/memory="5000M"/memory="256M"/; s/shadowsize="8192"/shadowsize="2048"/' "$S/assets/base/default.xml"; grep -q 'memory="256M"' "$S/assets/base/default.xml" || fail "memory setting"; echo $a > "$B/src/SOURCE-OK.txt"; fi
[ -x "$PY" ] || "$UV" venv "$B/.venv" --python 3.10
"$UV" pip install --python "$PY" --no-deps -r pi/requirements-vlabench-pi.txt
if [ ! -f "$S/assets/OBJECTS-OK.txt" ]; then "$PY" setup/fetch_vlabench.py "$B/objects"; echo "simplifying the objects $(date +%T)"; nice -n 10 "$PY" setup/shrink_vlabench.py "$B/objects" "$S/assets"; echo ok > "$S/assets/OBJECTS-OK.txt"; rm -rf "$B/objects"; fi
rm -rf uv-cache; echo "ALL OK. Next: bash pi/run-vlabench.sh list"
