#!/bin/bash
# run.sh (Claude 2026-12-26): plays robot episodes on a Raspberry Pi 5; downloads the model on first use and checks its sha256.
# usage: bash pi/run.sh aloha|metaworld [--task T] [--episodes N] [--seed LAYOUT] [--view]     bash pi/run.sh metaworld --task list
# Videos: outputs/. --view opens the 3D window (needs a desktop session). Memory: about 0.5 GB for aloha, 1.5 GB for metaworld.
set -euo pipefail
R=$(cd "$(dirname "$0")/.." && pwd); cd "$R"; S=${1:-}; [ $# = 0 ] || shift
case $S in
  aloha) M=act-aloha-sim-transfer-cube-f32.gguf; H=96c8f432f3db2d0cdfbcd74e9db09bc7b80632be49cce2503b4e79ba287c56a7
         U=https://huggingface.co/ravediamond/act-aloha-sim-transfer-cube-gguf/resolve/f319a4f3c1ea908502f52692624e6db3e663888c/$M ;;
  metaworld) M=smolvla-metaworld.gguf; H=d6c973f1ef60feabee7bdccc19847f6c794b007ef0a7880c96f4242d5c022019
         U=https://github.com/koza-coder/robot-sim/releases/download/v0.8.0/$M ;;
  *) sed -n 3,4p "$0"; exit 2 ;;
esac
[ -x simulators/.venv/bin/python ] || { echo "FAILED: run bash pi/install.sh first"; exit 1; }
if [[ " $* " != *" --task list "* && ! -f models/$M ]]; then
  mkdir -p models; curl -fL -C - -o models/$M.part "$U"; echo "$H  models/$M.part" | sha256sum -c - || { rm -f models/$M.part; echo "FAILED: model hash, run again"; exit 1; }
  mv models/$M.part models/$M
fi
MUJOCO_GL=egl exec simulators/.venv/bin/python -u simulators/sim_client.py $S --server server/vla-server --weight-dtype f16 --model models/$M --out outputs "$@"
