#!/bin/bash
# run-vlabench.sh (Claude 2026-12-26): VLABench episodes with SmolVLA on a Raspberry Pi 5 with 8 GB. Downloads the model on first use (0.8 GB) and checks its sha256. Videos: outputs/
# usage: bash pi/run-vlabench.sh TASK [EPISODES=1] [STEP_LIMIT=300] [LAYOUT=1000]     bash pi/run-vlabench.sh list
# The robot looks again every 20 steps, about 22 s per model answer: 4 to 7 minutes per episode. REPLAY=50 in front of the command: every 50 steps, the model's own setting.
# Needs 4 GB free memory at the start, stops itself when less than 1.2 GB is left.
set -uo pipefail
R=$(cd "$(dirname "$0")/.." && pwd); cd "$R"; fail() { echo "FAILED: $*"; exit 1; }; avail() { awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo; }
T=${1:-}; B=$R/vlabench-sim; PY=$B/.venv/bin/python; M=models/smolvla-vlabench.gguf; H=b0cdf35338acfb99e3d045b59871e7b6ff93019a1a8cc8954d7d885a0b6ce38f
if [ "$T" = list ]; then cat pi/vlabench-tasks.txt; exit 0; fi
[[ "$T" =~ ^[a-z][a-z_]+$ ]] || { sed -n 3,4p "$0"; exit 2; }
[ -f "$B/src/VLABench/assets/OBJECTS-OK.txt" ] || fail "run bash pi/install-vlabench.sh first"
[ $(avail) -gt 4000 ] || fail "only $(avail) MB memory free, 4000 needed: close other programs"
if [ ! -f $M ]; then mkdir -p models; curl -fL -C - -o $M.part https://github.com/koza-coder/robot-sim/releases/download/v0.11.0/smolvla-vlabench.gguf || fail "model download, run again"
  echo "$H  $M.part" | sha256sum -c - || { rm -f $M.part; fail "model hash, run again"; }; mv $M.part $M; fi
O=outputs/vlabench-$T-$(date +%Y%m%d-%H%M%S); mkdir -p "$O"; cp=; trap '[ -z "$cp" ] || { pkill -P $cp; kill $cp; } 2>/dev/null' EXIT
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl PYTHONUNBUFFERED=1 OMP_NUM_THREADS=4 PYTHONPATH=$B/src:$R/setup
"$PY" simulators/vlabench_client.py $T --server server/vla-server --model $M --episodes ${2:-1} --steps ${3:-300} --seed ${4:-1000} --replay ${REPLAY:-20} --out "$O" > "$O/client.log" 2>&1 & cp=$!; low=99999; echo "playing $T, log: $O/client.log"
while kill -0 $cp 2>/dev/null; do m=$(avail); [ $m -ge $low ] || low=$m; [ $m -ge 1200 ] || fail "stopped, only $m MB memory left"; sleep 1; done
wait $cp; rc=$?; cp=; grep -E '^(instruction|EPISODE)' "$O/client.log"; [ $rc = 0 ] && grep -q ^EPISODE "$O/client.log" || { tail -n 6 "$O/client.log"; fail "see $O/client.log"; }
echo "least free memory: $low MB"; find "$O" -name '*.mp4'
