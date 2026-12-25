#!/bin/bash
# install.sh (Claude 2026-12-26): gym-aloha and Meta-World on a Raspberry Pi 5 (Raspberry Pi OS / Debian 13 "trixie", 64 bit).
# Everything goes into this folder (simulators/.venv, tools/, python/, uv-cache/); only the system libraries below need apt. About 1.4 GB, needs a Linux file system.
# usage: bash pi/install.sh        Run again = continues.
set -euo pipefail
R=$(cd "$(dirname "$0")/.." && pwd); cd "$R"
fail() { echo "FAILED install: $*"; exit 1; }
[ "$(uname -m)" = aarch64 ] || fail "this package is for 64-bit ARM"
grep -qw asimddp /proc/cpuinfo || fail "this processor is older than the Raspberry Pi 5 (no dot product instructions); build the server yourself with pi/build.sh"
need=(); for p in libprotobuf32t64 libzmq5 libgomp1 libegl1 libgl1 curl; do dpkg -s $p > /dev/null 2>&1 || need+=($p); done
[ ${#need[@]} = 0 ] || fail "system packages missing. Run: sudo apt install ${need[*]}"
if ldd server/vla-server | grep 'not found'; then fail "the server misses the libraries above (is this Debian 13?)"; fi
export UV_CACHE_DIR=$R/uv-cache UV_PYTHON_INSTALL_DIR=$R/python UV_LINK_MODE=copy; UV=$R/tools/uv
if [ ! -x "$UV" ]; then
  mkdir -p tools; curl -fL -o tools/uv.tar.gz https://github.com/astral-sh/uv/releases/download/0.13.7/uv-aarch64-unknown-linux-gnu.tar.gz
  echo "71279f8d3c67241e807b9d8db872d1bf541579fb9f08b7d1eb1682196d1e57dc  tools/uv.tar.gz" | sha256sum -c - || fail "uv hash"
  tar -xzf tools/uv.tar.gz -C tools --strip-components=1
fi
[ -x simulators/.venv/bin/python ] || "$UV" venv simulators/.venv --python 3.12
"$UV" pip install --python simulators/.venv/bin/python --only-binary :all: -r setup/requirements-simulators.txt
for s in aloha metaworld; do MUJOCO_GL=egl simulators/.venv/bin/python simulators/sim_client.py $s --no-model --steps 40 --out outputs/setup-test | grep RESULT || fail "drawing test $s"; done
echo "ALL OK (the drawing tests end with 0/1: no robot model was used there). Next: bash pi/run.sh aloha"
