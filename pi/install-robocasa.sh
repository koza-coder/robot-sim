#!/bin/bash
# install-robocasa.sh (Claude 2026-12-26): RoboCasa (home kitchens) on a Raspberry Pi 5 with 8 GB. Does not need the other install scripts. Everything stays in this folder: robocasa-sim/. Run again = continues.
# usage: bash pi/install-robocasa.sh     The graphics are reduced to 512 pixels: with the original ones a kitchen does not fit into 8 GB.
set -euo pipefail
R=$(cd "$(dirname "$0")/.." && pwd); cd "$R"
fail() { echo "FAILED install-robocasa: $*"; exit 1; }
[ "$(uname -m)" = aarch64 ] || fail "this package is for 64-bit ARM"
need=(); for p in libprotobuf32t64 libzmq5 libgomp1 libegl1 libgl1 curl unzip; do dpkg -s $p > /dev/null 2>&1 || need+=($p); done
[ ${#need[@]} = 0 ] || fail "system packages missing. Run: sudo apt install ${need[*]}"
. pi/uv.sh
B=$R/robocasa-sim; PY=$B/.venv/bin/python; mkdir -p "$B"
src() { # folder, address
  [ -f "$B/$1/SOURCE-OK.txt" ] && return; echo "downloading $1"; rm -rf "$B/$1" "$B/src-tmp"; mkdir -p "$B/src-tmp"; curl -fsSL "$2" | tar -xz -C "$B/src-tmp" --strip-components=1
  if [ $1 = eval ]; then mv "$B/src-tmp/eval" "$B/eval"; else mv "$B/src-tmp" "$B/$1"; fi; echo "$2" > "$B/$1/SOURCE-OK.txt"; rm -rf "$B/src-tmp"; }
src eval https://codeload.github.com/VinRobotics/vla.cpp/tar.gz/ed9d038e9
src robosuite https://codeload.github.com/ARISE-Initiative/robosuite/tar.gz/5ce6643f3092639d08f7b0f90ed1c6a84f50552c
src robocasa https://codeload.github.com/robocasa/robocasa/tar.gz/3443cdf3dd20f9ae8ed41adba442059b506891d0
[ -x "$PY" ] || "$UV" venv "$B/.venv" --python 3.11
"$UV" pip install --python "$PY" --no-deps -r pi/requirements-robocasa-pi.txt
"$UV" pip install --python "$PY" --no-deps -e "$B/robosuite" -e "$B/robocasa"
for p in robosuite robocasa; do [ -f "$B/$p/$p/macros_private.py" ] || cp "$B/$p/$p/macros.py" "$B/$p/$p/macros_private.py"; done
A=$B/robocasa/robocasa/models/assets
pack() { # name, Box id, folder, bytes: the graphics packs of RoboCasa's own download script, one after the other
  local d=$A/$3 z=$B/$1.zip; [ -f "$d/.$1.ok" ] && return; echo "downloading $1 ($(($4 / 1000000)) MB) $(date +%T)"
  curl -fsSL --retry 5 -C - -o "$z" https://utexas.box.com/shared/static/$2.zip || true; [ "$(stat -c %s "$z" 2>/dev/null)" = $4 ] || fail "$1 is not complete, run again"
  mkdir -p "$(dirname "$d")"; unzip -q -o "$z" -d "$(dirname "$d")"; [ -n "$(ls "$d")" ] || fail "$1 unpack"; touch "$d/.$1.ok"; rm "$z"; }
pack tex 4i85ileasdvstmlln5sbvzptz7keuoy1 textures 543180421
pack fixtures_lw idbncsadpnaz1jfl4i6m8qejawk7p9pi fixtures 529745465
pack objs_lw vckqvvkh1z8t69k8qcpcmee6k66stii4 objects/lightwheel 791939656
pack tex_generative ebaad09k82tmfmlq6ohdkmrh8izl9vn5 generative_textures 1184675536
echo "reducing the pictures $(date +%T)"; nice -n 10 "$PY" setup/shrink_robocasa.py "$A"
rm -rf uv-cache; echo "ALL OK. Next: bash pi/run-robocasa.sh list"
