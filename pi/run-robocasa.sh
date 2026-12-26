#!/bin/bash
# run-robocasa.sh (Claude 2026-12-26): RoboCasa kitchen episodes with SmolVLA on a Raspberry Pi 5 with 8 GB. Downloads the model on first use (0.8 GB) and checks its sha256. Videos: outputs/
# usage: bash pi/run-robocasa.sh TASK [EPISODES=1] [STEP_LIMIT=the benchmark's] [LAYOUT=42]     bash pi/run-robocasa.sh list
# The robot looks again every 25 steps. REPLAY=50 in front of the command: every 50 steps, the model's own setting, half the time, fewer successes in our tries.
# About 20 s per model answer, one answer per 25 steps: 7 to 17 minutes per episode. Needs 4.5 GB free memory at the start, stops itself when less than 1.2 GB is left.
set -uo pipefail
R=$(cd "$(dirname "$0")/.." && pwd); cd "$R"; fail() { echo "FAILED: $*"; exit 1; }; avail() { awk '/MemAvailable/{print int($2/1024)}' /proc/meminfo; }
T=${1:-}; B=$R/robocasa-sim; PY=$B/.venv/bin/python; M=models/smolvla-robocasa.gguf; H=bc12c192418eaf092b47f08ede07ba08797541dce4160d1394e4b0c60fb47c5c
if [ "$T" = list ]; then cat pi/robocasa-tasks.txt; exit 0; fi
[[ "$T" =~ ^[A-Z][A-Za-z]+$ ]] || { sed -n 3,5p "$0"; exit 2; }
[ -x "$PY" ] || fail "run bash pi/install-robocasa.sh first"
[ $(avail) -gt 4500 ] || fail "only $(avail) MB memory free, 4500 needed: close other programs"
if [ ! -f $M ]; then mkdir -p models; curl -fL -C - -o $M.part https://github.com/koza-coder/robot-sim/releases/download/v0.10.0/smolvla-robocasa.gguf || fail "model download, run again"
  echo "$H  $M.part" | sha256sum -c - || { rm -f $M.part; fail "model hash, run again"; }; mv $M.part $M; fi
O=outputs/robocasa-$T-$(date +%Y%m%d-%H%M%S); mkdir -p "$O"; P=$((20000 + RANDOM % 20000)); cp=
server/vla-server --bind tcp://127.0.0.1:$P --weight-dtype f16 $M > "$O/server.log" 2>&1 & sp=$!; trap 'kill $sp $cp 2>/dev/null' EXIT
for _ in $(seq 1 120); do grep -q 'vla-server: loaded' "$O/server.log" && break; kill -0 $sp 2>/dev/null || { tail -n 5 "$O/server.log"; fail "server"; }; sleep 1; done
export MUJOCO_GL=egl PYOPENGL_PLATFORM=egl PYTHONUNBUFFERED=1 HF_HOME=$R/models/hf OMP_NUM_THREADS=4
A=(--arch smolvla --task $T --n-episodes ${2:-1} --seed ${4:-42} --output-dir "$O" --vla-addr tcp://127.0.0.1:$P --n-action-steps ${REPLAY:-25}); [ -z "${3:-}" ] || A+=(--max-episode-steps $3)
"$PY" simulators/robocasa_client.py "${A[@]}" > "$O/client.log" 2>&1 & cp=$!; low=99999; echo "playing $T, log: $O/client.log"
while kill -0 $cp 2>/dev/null; do m=$(avail); [ $m -ge $low ] || low=$m; [ $m -ge 1200 ] || { kill $cp; sleep 2; kill -9 $cp 2>/dev/null; fail "stopped, only $m MB memory left"; }; sleep 1; done
wait $cp || { grep -v WARN "$O/client.log" | tail -n 6; fail "see $O/client.log"; }
S=$(find "$O" -name summary.json); [ -n "$S" ] || fail "no result, see $O/client.log"
"$PY" -c "import json,sys; d=json.load(open(sys.argv[1])); print('RESULT %s: %d of %d successful, %d steps' % (d['task'], d['successes'], d['attempted_episodes'], d['steps']))" "$S"
echo "least free memory: $low MB"; find "$O" -name '*.mp4'
