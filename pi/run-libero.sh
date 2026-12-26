#!/bin/bash
# run-libero.sh (Claude 2026-12-26): LIBERO episodes with SmolVLA on a Raspberry Pi 5. Downloads the model on first use (1.1 GB) and checks its sha256. Videos: outputs/
# usage: bash pi/run-libero.sh SET TASK [EPISODES=1] [STEP_LIMIT=300] [LAYOUT=0]
#   SET: spatial, object, goal, 10 (long), 90; with LIBERO-PRO also spatial, object, goal, 10 plus _lan (reworded), _object, _swap (positions), _task     TASK: 0-9 (90: 0-89)
# About 13-16 s per model answer, one answer per 10 steps: up to 8 minutes for 300 steps. Memory: about 2 GB. VIEW=1 opens the 3D window (needs a desktop session).
set -uo pipefail
R=$(cd "$(dirname "$0")/.." && pwd); cd "$R"; fail() { echo "FAILED: $*"; exit 1; }
[[ "${1:-}" =~ ^(90|(spatial|object|goal|10)(_(lan|object|swap|task))?)$ && "${2:-}" =~ ^[0-9]+$ ]] || { sed -n 3,4p "$0"; exit 2; }
S=$1; T=$2; N=${3:-1}; M=models/smolvla-libero.gguf; H=6fb2d475c98b4c2cef3e27c4eff4e67b483740cbf983fff320a3b8a5e5f74fe8; C=libero-config
[ -x .venv/bin/python ] || fail "run bash pi/install-libero.sh first"
if [[ $S == *_* ]]; then C=libero-pro-config; export ROBOT_SIM_PRO=1; [ -f $C/config.yaml ] || fail "run bash pi/install-libero.sh pro first"; fi
if [ ! -f $M ]; then mkdir -p models; curl -fL -C - -o $M.part https://huggingface.co/vrfai/smolvla-libero-gguf/resolve/349851cd4e872d199c75e1802f037c8026767190/smolvla-libero.gguf || fail "model download, run again"
  echo "$H  $M.part" | sha256sum -c - || { rm -f $M.part; fail "model hash, run again"; }; mv $M.part $M; fi
O=outputs/libero-$(date +%Y%m%d-%H%M%S); mkdir -p "$O"; P=$((20000 + RANDOM % 20000))
server/vla-server --bind tcp://127.0.0.1:$P --weight-dtype f16 $M > "$O/server.log" 2>&1 & sp=$!; trap 'kill $sp 2>/dev/null' EXIT
for _ in $(seq 1 120); do grep -q 'vla-server: loaded' "$O/server.log" && break; kill -0 $sp 2>/dev/null || { tail -n 5 "$O/server.log"; fail "server"; }; sleep 1; done
export LIBERO_CONFIG_PATH=$R/$C PYTHONPATH=$R/LIBERO MUJOCO_GL=egl PYOPENGL_PLATFORM=egl PYTHONUNBUFFERED=1 HF_HOME=$R/models/hf ROBOT_SIM_MAX_STEPS=${4:-300} ROBOT_SIM_START=${5:-0} ROBOT_SIM_VIEWER=${VIEW:-0}
.venv/bin/python classic-renderer/run_client.py --arch smolvla --task libero_$S --task-id $T --n-episodes $N --n-action-steps 10 --output-dir "$O" --vla-addr tcp://127.0.0.1:$P 2>&1 | tee "$O/client.log" | grep --line-buffered -E '^PROGRESS|^\*\*\* Episode|Success rate|Error'
grep -q 'Success rate' "$O/client.log" || { tail -n 5 "$O/client.log"; fail "no result, see $O/client.log"; }
find "$O" -name '*.mp4'
