#!/usr/bin/env bash
# Serve, annotate and stop without requiring an attended shell or API key.
#SBATCH --job-name=unsc-annotate
#SBATCH --partition=GPU
#SBATCH --gres=gpu:h100:1
#SBATCH --nodes=1
#SBATCH --ntasks=1
#SBATCH --cpus-per-task=8
# Per card, because the GPU partition charges memory per card: without an
# explicit --mem-per-gpu its DefMemPerGPU bills a quarter of the node for each
# card, and a plain --mem does not lower that. Two cards then need half the
# node free and can wait days; at 128G a card, `--gres=gpu:h100:2` asks for
# 256G and started within seconds (job 780174). See docs/CLUSTER.md.
#SBATCH --mem-per-gpu=128G
#SBATCH --time=24:00:00
#SBATCH --output=logs/annotate-%j.out
#SBATCH --error=logs/annotate-%j.err

set -euo pipefail
REPO="${UNSC_REPO:-${SLURM_SUBMIT_DIR:-$PWD}}"
source "$REPO/scripts/cluster/env.sh"

export HF_HUB_OFFLINE="${HF_HUB_OFFLINE:-1}"
export TRANSFORMERS_OFFLINE="${TRANSFORMERS_OFFLINE:-1}"
# Slurm writes the log to a file, where Python buffers output in blocks: the
# log of a running or killed job would lag, or lose, its last lines.
export PYTHONUNBUFFERED="${PYTHONUNBUFFERED:-1}"
configure_annotation_model
set_threads
cd "$REPO"

# Every array element owns one run directory and resumes only its assigned speeches.
if [[ -n "${UNSC_BATCH_PLAN:-}" ]]; then
  if [[ -n "${UNSC_LIMIT:-}" || "${UNSC_SMOKE:-0}" == 1 ]]; then
    echo "ERROR: batch plans cannot be combined with smoke or limit settings." >&2
    exit 2
  fi
  : "${SLURM_ARRAY_TASK_ID:?batch plans require a Slurm array task}"
  export UNSC_RUN_ID="${UNSC_RUN_ID:?set the base run id}-batch-${SLURM_ARRAY_TASK_ID}"
fi

# Refuse stale corpus or client configuration before loading 52 GB of weights.
load_python
activate_annotator
"$VENV/bin/python3" scripts/preflight_annotation.py

# A server already listening here belongs to another job on this node, and the
# readiness check below would take it for this job's own.
"$VENV/bin/python3" - "$VLLM_PORT" <<'PY'
import socket, sys

with socket.socket() as probe:
    try:
        probe.bind(("127.0.0.1", int(sys.argv[1])))
    except OSError:
        raise SystemExit(f"ERROR: port {sys.argv[1]} is already in use on this node; set VLLM_PORT")
PY

SERVER_PID=""
stop_server() {
  if [[ -n "$SERVER_PID" ]] && kill -0 "$SERVER_PID" 2>/dev/null; then
    kill "$SERVER_PID" 2>/dev/null || true
    wait "$SERVER_PID" 2>/dev/null || true
  fi
}
trap stop_server EXIT INT TERM

echo "==> $(date '+%F %T') | node=$(hostname) | $VLLM_MODEL_ID@$VLLM_MODEL_REVISION"
report_gpu

(
  unset PYTHONPATH
  load_python
  activate_vllm
  SERVE=(
    vllm serve "$VLLM_MODEL_ID"
    --revision "$VLLM_MODEL_REVISION"
    --served-model-name "$VLLM_MODEL_ID"
    --host 127.0.0.1
    --port "$VLLM_PORT"
    --max-model-len "$VLLM_MAX_MODEL_LEN"
    --max-num-seqs "$VLLM_MAX_NUM_SEQS"
    --tensor-parallel-size "$VLLM_TENSOR_PARALLEL_SIZE"
    --gpu-memory-utilization "$VLLM_GPU_MEMORY_UTILIZATION"
    --reasoning-parser "$VLLM_REASONING_PARSER"
    --enable-prefix-caching
  )
  [[ "$VLLM_QUANTIZATION" != none ]] && SERVE+=(--quantization "$VLLM_QUANTIZATION")
  [[ "$VLLM_TRUST_REMOTE_CODE" == 1 ]] && SERVE+=(--trust-remote-code)
  [[ "$VLLM_LANGUAGE_MODEL_ONLY" == 1 ]] && SERVE+=(--language-model-only)
  exec srun "${SERVE[@]}"
) &
SERVER_PID=$!

# Readiness uses the standard library from the locked interpreter and never
# sends corpus text. The loop also notices a server that died during startup.
load_python
activate_annotator
# Assigned, then exported: `export VAR="$(cmd)"` returns export's status, so a
# failing command did not stop the job. 14 refuses an empty field, but only
# after the weights have loaded, and a failed nvidia-smi still counted "0"
# GPUs, which it would have recorded. One call serves both GPU fields.
VLLM_VERSION="$("$VLLM_VENV/bin/python" -c 'import vllm; print(vllm.__version__)')"
gpus="$(nvidia-smi --query-gpu=name --format=csv,noheader)"
VLLM_GPU_MODEL="${gpus%%$'\n'*}"
VLLM_GPU_COUNT="$(printf '%s\n' "$gpus" | wc -l)"
export VLLM_VERSION VLLM_GPU_MODEL VLLM_GPU_COUNT
python - "$VLLM_BASE_URL" "$SERVER_PID" <<'PY'
import os, sys, time, urllib.request

url = sys.argv[1].removesuffix("/v1") + "/health"
pid = int(sys.argv[2])
for _ in range(300):
    try:
        with urllib.request.urlopen(url, timeout=2) as response:
            if response.status == 200:
                print(f"==> ready: {url}")
                raise SystemExit(0)
    except Exception:
        try:
            os.kill(pid, 0)
        except OSError:
            raise SystemExit("ERROR: vLLM exited before becoming ready")
        time.sleep(2)
raise SystemExit("ERROR: vLLM did not become ready within 10 minutes")
PY

python scripts/probe_reasoning.py \
  --run-id "${UNSC_RUN_ID:?set UNSC_RUN_ID to a new, stable run id}" \
  --model "$VLLM_MODEL_ID" \
  --model-revision "$VLLM_MODEL_REVISION" \
  --reasoning-location "$VLLM_REASONING_LOCATION" \
  --levels "$VLLM_REASONING_LEVELS" \
  --speeches "${UNSC_REASONING_PROBE_SPEECHES:-3}" \
  --spares "${UNSC_REASONING_PROBE_SPARES:-2}" \
  --temperature "$VLLM_TEMPERATURE" \
  --top-p "$VLLM_TOP_P"

ARGS=(
  --run-id "${UNSC_RUN_ID:?set UNSC_RUN_ID to a new, stable run id}"
  --model "$VLLM_MODEL_ID"
  --reasoning-effort "$VLLM_REASONING_EFFORT"
  --reasoning-location "$VLLM_REASONING_LOCATION"
  --concurrency "${UNSC_ANNOTATION_CONCURRENCY:-4}"
  --temperature "$VLLM_TEMPERATURE"
  --top-p "$VLLM_TOP_P"
)
if [[ -n "${UNSC_LIMIT:-}" ]]; then ARGS+=(--limit "$UNSC_LIMIT"); fi
if [[ "${UNSC_SMOKE:-0}" == 1 ]]; then ARGS+=(--smoke); fi
if [[ "${UNSC_RETRY_FAILURES:-0}" == 1 ]]; then ARGS+=(--retry-failures); fi
if [[ -n "${UNSC_BATCH_PLAN:-}" ]]; then
  ARGS+=(--batch-plan "$UNSC_BATCH_PLAN" --batch-index "$SLURM_ARRAY_TASK_ID")
fi

python scripts/14_llm_annotate.py "${ARGS[@]}"
echo "==> $(date '+%F %T') | annotation pass ended; stopping server."
