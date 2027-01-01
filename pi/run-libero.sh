#!/bin/bash
# run-libero.sh (Claude 2026-12-26): LIBERO episodes with TurboVLA or SmolVLA on a Raspberry Pi 5. Downloads the model on first use (0.9 or 1.1 GB) and checks its sha256. Videos: outputs/
# usage: [MODEL=smolvla] bash pi/run-libero.sh SET TASK [EPISODES=1] [STEP_LIMIT=300, set 10: 500] [LAYOUT=0]
#   SET: spatial, object, goal, 10 (long), 90; with LIBERO-PRO also spatial, object, goal, 10 plus _lan (reworded), _object, _swap (positions), _task     TASK: 0-9 (90: 0-89)
# TurboVLA (default): about 2.5 s per answer, one answer per 12 steps, 1 to 3 minutes per episode. SmolVLA: 13-17 s, one per 10 steps, up to 9 minutes for 300 steps; it uses 2 noise steps per answer as on Windows (VLA_NUM_STEPS=10 = the model's own number). Memory: about 2 GB. VIEW=1 opens the 3D window (needs a desktop session).
set -uo pipefail
R=$(cd "$(dirname "$0")/.." && pwd); cd "$R"; fail() { echo "FAILED: $*"; exit 1; }
[[ "${1:-}" =~ ^(90|(spatial|object|goal|10)(_(lan|object|swap|task))?)$ && "${2:-}" =~ ^[0-9]+$ ]] || { sed -n 3,5p "$0"; exit 2; }
S=$1; T=$2; N=${3:-1}; C=libero-config; A=${MODEL:-turbovla}; LIM=300; [[ $S == 10* ]] && LIM=500
case $A in  # file, sha256, address, steps per answer
  turbovla) M=turbovla-libero-f32.gguf; H=6f44aa37f65d9210e46732ebd987ebe19ffb6a87a8b1168f5e603d88dd8c6131; U=turbovla-libero-gguf/resolve/3486fe301e08d41f296a298d1553505bba54df90; RP=12;;
  smolvla) M=smolvla-libero.gguf; H=6fb2d475c98b4c2cef3e27c4eff4e67b483740cbf983fff320a3b8a5e5f74fe8; U=smolvla-libero-gguf/resolve/349851cd4e872d199c75e1802f037c8026767190; RP=10; export VLA_NUM_STEPS=${VLA_NUM_STEPS:-2};;
  *) fail "MODEL is turbovla or smolvla";;
esac; F=$M; M=models/$F
[ -x .venv/bin/python ] || fail "run bash pi/install-libero.sh first"
if [[ $S == *_* ]]; then C=libero-pro-config; export ROBOT_SIM_PRO=1; [ -f $C/config.yaml ] || fail "run bash pi/install-libero.sh pro first"; fi
if [ ! -f $M ]; then mkdir -p models; curl -fL -C - -o $M.part https://huggingface.co/vrfai/$U/$F || fail "model download, run again"
  echo "$H  $M.part" | sha256sum -c - || { rm -f $M.part; fail "model hash, run again"; }; mv $M.part $M; fi
O=outputs/libero-$(date +%Y%m%d-%H%M%S); mkdir -p "$O"; P=$((20000 + RANDOM % 20000))
server/vla-server --bind tcp://127.0.0.1:$P --weight-dtype f16 $M > "$O/server.log" 2>&1 & sp=$!; trap 'kill $sp 2>/dev/null' EXIT
for _ in $(seq 1 120); do grep -q 'vla-server: loaded' "$O/server.log" && break; kill -0 $sp 2>/dev/null || { tail -n 5 "$O/server.log"; fail "server"; }; sleep 1; done
export LIBERO_CONFIG_PATH=$R/$C PYTHONPATH=$R/LIBERO MUJOCO_GL=egl PYOPENGL_PLATFORM=egl PYTHONUNBUFFERED=1 HF_HOME=$R/models/hf ROBOT_SIM_MAX_STEPS=${4:-$LIM} ROBOT_SIM_START=${5:-0} ROBOT_SIM_VIEWER=${VIEW:-0}
.venv/bin/python classic-renderer/run_client.py --arch $A --task libero_$S --task-id $T --n-episodes $N --n-action-steps $RP --output-dir "$O" --vla-addr tcp://127.0.0.1:$P 2>&1 | tee "$O/client.log" | grep --line-buffered -E '^PROGRESS|^\*\*\* Episode|Success rate|Error'
grep -q 'Success rate' "$O/client.log" || { tail -n 5 "$O/client.log"; fail "no result, see $O/client.log"; }
find "$O" -name '*.mp4'
