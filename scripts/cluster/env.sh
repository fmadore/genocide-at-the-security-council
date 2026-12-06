#!/usr/bin/env bash
# ---------------------------------------------------------------------------
# Shared settings for every cluster script. Sourced by setup_env.sh,
# download_models.sh, smoke.sh and the submit_*.sh jobs.
#
# Nothing here identifies a person or a machine. Account name, host and paths
# all come from $USER, from the `festus` ssh alias in your own ~/.ssh/config, or
# from $REPO/.env — which is git-ignored. See docs/CLUSTER.md.
#
# Every value can be overridden from the environment without editing this file:
#     UNSC_VENV=/scratch/$USER/venv sbatch scripts/cluster/submit_embed.sh
# ---------------------------------------------------------------------------

# Repo root. Under `sbatch` the submit script sets REPO from $SLURM_SUBMIT_DIR
# first — the spooled copy of the script cannot locate the repository itself.
REPO="${REPO:-$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)}"

# Load $REPO/.env (KEY=VALUE). Variables already set in the environment win, so
# `UNSC_MODEL=x sbatch ...` still overrides the file. $USER/$HOME are expanded.
load_dotenv() {
  local f="$REPO/.env" line key val
  [[ -f "$f" ]] || return 0
  while IFS= read -r line || [[ -n "$line" ]]; do
    line="${line%%#*}"
    [[ "$line" != *=* ]] && continue
    key="${line%%=*}"; val="${line#*=}"
    key="${key//[[:space:]]/}"
    [[ -z "$key" ]] && continue
    val="${val#"${val%%[![:space:]]*}"}"; val="${val%"${val##*[![:space:]]}"}"
    val="${val%\"}"; val="${val#\"}"; val="${val%\'}"; val="${val#\'}"
    val="${val//\$\{USER\}/$USER}"; val="${val//\$USER/$USER}"
    val="${val//\$\{HOME\}/$HOME}"; val="${val//\$HOME/$HOME}"
    [[ -n "${!key+x}" ]] && continue   # never clobber an already-set variable
    export "$key=$val"
  done < "$f"
}
load_dotenv

# Two environments, created by setup_env.sh. /home is 15 GB and the torch wheels
# alone are ~4 GB, so both live on /workdir.
#
# `VENV` is the release pipeline's environment: requirements.lock, installed with
# hashes, and nothing else. Steps 00-05, 08 and 09 run here, so the artefacts
# that reach the dashboard are built by exactly the environment CI validates.
#
# `EXTRAS_VENV` is for the optional steps 06, 07 and 10. They cannot share the
# first one: umap-learn needs numba, numba does not yet support the numpy the
# lock pins, and pip resolves that by quietly downgrading numpy — which would
# leave the corpus being built by an environment that no longer matches its own
# reproducibility record. Keeping them apart means the optional steps never get
# to move the pinned pipeline. Their manifests record the versions they actually
# ran under, which is how any difference is read back later.
VENV="${UNSC_VENV:-/workdir/$USER/unsc/venv}"
EXTRAS_VENV="${UNSC_EXTRAS_VENV:-/workdir/$USER/unsc/venv-extras}"
VLLM_VENV="${UNSC_VLLM_VENV:-/workdir/$USER/unsc/venv-vllm}"
VLLM_REQUIREMENTS="${UNSC_VLLM_REQUIREMENTS:-requirements-vllm.txt}"
# Qwen4 needs a vLLM no release carries yet (requirements-vllm-qwen4.txt), so its
# server gets an environment of its own and the pinned one stays untouched.
# Chosen here, not in configure_annotation_model, because serve_annotation.sh
# and download_annotation_model.sh activate the server before configuring it.
if [[ "${UNSC_ANNOTATION_MODEL:-}" == qwen4 ]]; then
  VLLM_VENV="${UNSC_VLLM_VENV:-/workdir/$USER/unsc/venv-vllm-qwen4}"
  VLLM_REQUIREMENTS="${UNSC_VLLM_REQUIREMENTS:-requirements-vllm-qwen4.txt}"
fi
LLM_CLIENT_PACKAGES="${UNSC_LLM_CLIENT_PACKAGES:-/workdir/$USER/unsc/llm-client}"

# Hugging Face cache — /workdir (3 TB), never /home (15 GB).
export HF_HOME="${HF_HOME:-/workdir/$USER/unsc/hf_cache}"
# Compilation and package caches can also fill the small home filesystem.
export PIP_CACHE_DIR="${PIP_CACHE_DIR:-$(dirname "$VLLM_VENV")/pip_cache}"
export VLLM_CACHE_ROOT="${VLLM_CACHE_ROOT:-$(dirname "$VLLM_VENV")/vllm_cache}"

# Where the corpus lives on the cluster. `data/` inside the repo is a symlink to
# this, created by setup_env.sh: 900 MB of parquet does not belong on /home, but
# lib/paths.py resolves everything relative to the repository root and
# lib/artifacts.py records provenance paths relative to it too. A symlink keeps
# both true without giving the pipeline an environment-dependent path.
# shellcheck disable=SC2034  # read by setup_env.sh, which sources this file
DATA_STORE="${UNSC_DATA_STORE:-/workdir/$USER/unsc/data}"

# Lmod module providing Python. `module -t avail python` on Festus currently
# offers 3.10.20, 3.12.4 and 3.13.3; the repository targets 3.12 (pyproject.toml).
PYTHON_MODULE="${UNSC_PYTHON_MODULE:-python/3.12.4}"

# Run `module load` safely under the submit scripts' `set -euo pipefail`.
# lmod's bash init reads $LD_LIBRARY_PATH; if it is unset (as on a freshly
# powered-up node) `set -u` makes `module` abort with "LD_LIBRARY_PATH: unbound
# variable", which silently leaves the module unloaded and the venv interpreter
# then cannot find its shared libraries. Bind the variable and relax `set -u`
# only around the call, then restore it.
_module_load() {
  command -v module >/dev/null 2>&1 || return 0
  local had_u=0; case "$-" in *u*) had_u=1;; esac
  set +u
  export LD_LIBRARY_PATH="${LD_LIBRARY_PATH:-}"
  module load "$@"
  local rc=$?
  [ "$had_u" -eq 1 ] && set -u
  return $rc
}

# A no-op off-cluster, so the same scripts run on a laptop for a smoke test.
load_python() { _module_load "$PYTHON_MODULE"; }

_activate() {
  local path="$1" what="$2"
  if [[ ! -f "$path/bin/activate" ]]; then
    echo "ERROR: no $what environment at $path — run scripts/cluster/setup_env.sh on the login node first." >&2
    exit 1
  fi
  # shellcheck disable=SC1091
  source "$path/bin/activate"
  echo "==> environment: $what ($path)"
}

#: The locked environment — steps 00-05, 08, 09.
activate_venv() { _activate "$VENV" "locked"; }

#: The optional-steps environment — 06, 07, 10.
activate_extras() { _activate "$EXTRAS_VENV" "extras"; }

# The annotator uses the locked pipeline interpreter plus a target-installed
# protocol client. This keeps the release environment byte-for-byte locked and
# keeps vLLM's torch resolver in the third, serving-only environment.
activate_annotator() {
  activate_venv
  if [[ ! -d "$LLM_CLIENT_PACKAGES" ]]; then
    echo "ERROR: no annotation client at $LLM_CLIENT_PACKAGES — run setup_env.sh." >&2
    exit 1
  fi
  export PYTHONPATH="$LLM_CLIENT_PACKAGES${PYTHONPATH:+:$PYTHONPATH}"
  echo "==> overlay: annotation protocol client ($LLM_CLIENT_PACKAGES)"
}

activate_vllm() { _activate "$VLLM_VENV" "vLLM serving"; }

# Immutable instrument profiles. Override deployment state (port, cache,
# concurrency) freely; changing an analytical input such as revision,
# quantisation or reasoning level must produce a different manifest/run id.
configure_annotation_model() {
  local profile="${UNSC_ANNOTATION_MODEL:-qwen}"
  case "$profile" in
    qwen)
      VLLM_MODEL_ID="${VLLM_MODEL_ID:-Qwen/Qwen3.8-27B}"
      VLLM_MODEL_REVISION="${VLLM_MODEL_REVISION:-1d4bf0f2ff6012fd82039f2fa52739d0dd7c60c0}"
      VLLM_REASONING_PARSER="${VLLM_REASONING_PARSER:-qwen3}"
      VLLM_REASONING_EFFORT="${VLLM_REASONING_EFFORT:-xhigh}"
      VLLM_REASONING_LEVELS="${VLLM_REASONING_LEVELS:-low,medium,xhigh}"
      VLLM_REASONING_LOCATION="${VLLM_REASONING_LOCATION:-chat_template_kwargs}"
      ;;
    # Qwen4-35B-A3B, released 4 December 2026: a sparse MoE (35B total, 3B
    # active) with a 20B n-gram embedding table that vLLM keeps in host memory.
    # The official FP8 checkpoint is served, because its 39.7 GB of GPU-resident
    # weights fit one H100 with room for the cache; the bf16 one (72.7 GB) does
    # not. FP8 is therefore part of this instrument, not a deployment choice.
    #
    # Same transport as `qwen`: `reasoning_effort` in chat_template_kwargs, at
    # xhigh so that its run compares with the published Qwen3.8 run. The model
    # accepts xhigh, high, low and off.
    #
    # Remote code: the checkpoint's reference tokenizer is Python in the model
    # repository (tokenization_qwen4.py, encoding_qwen4.py) and vLLM's recipe
    # serves it with --trust-remote-code. It is read from the pinned revision in
    # the offline cache, so the code that runs is fixed by the SHA below.
    #
    # Text only: --language-model-only skips the vision encoder this corpus never
    # uses and leaves its memory to the cache. No MTP speculative decoding, which
    # the recipe enables for speed: the other profiles run without it, and the
    # manifest records `speculative_decoding: null`.
    qwen4)
      VLLM_MODEL_ID="${VLLM_MODEL_ID:-Qwen/Qwen4-35B-A3B-FP8}"
      VLLM_MODEL_REVISION="${VLLM_MODEL_REVISION:-4d35041fcd017a5608bd83bb65388757919d029c}"
      VLLM_REASONING_PARSER="${VLLM_REASONING_PARSER:-qwen4}"
      VLLM_REASONING_EFFORT="${VLLM_REASONING_EFFORT:-xhigh}"
      VLLM_REASONING_LEVELS="${VLLM_REASONING_LEVELS:-low,high,xhigh}"
      VLLM_REASONING_LOCATION="${VLLM_REASONING_LOCATION:-chat_template_kwargs}"
      VLLM_QUANTIZATION="${VLLM_QUANTIZATION:-fp8}"
      VLLM_TRUST_REMOTE_CODE="${VLLM_TRUST_REMOTE_CODE:-1}"
      VLLM_LANGUAGE_MODEL_ONLY="${VLLM_LANGUAGE_MODEL_ONLY:-1}"
      ;;
    # `DeepSeek-V4.1-Flash` is deliberately NOT a fourth profile here, and the
    # reason is recorded so the question is not reopened from the model card
    # alone. Assessed 16 September 2026:
    #
    #   checkpoint                510 GB on disk at revision dba1be0a — 307 GB
    #                             backbone plus 203 GB of Engram lookup tables
    #   this cluster              4x H100 80 GB on one node = 320 GB
    #   architecture              DeepseekV41ForCausalLM / deepseek_v41, absent
    #                             from the pinned vLLM 0.28.0 registry (checked
    #                             on Festus) and from released 0.29.0; merged to
    #                             vLLM main 10-15 September 2026, after that
    #                             release
    #   Engram CPU/disk offload   still an open pull request upstream
    #
    # Experts are already FP4 and the dense weights FP8, so no further
    # quantisation recovers the gap, and DeepSeek's own reference inference
    # converts the weights for eight-way model parallelism. "Flash" names the
    # cost per token, not the size. Note the failure mode, the same one the
    # sibling `festus-transcribe` repository hit with Voxtral: the download step
    # would succeed, because it never consults the architecture registry, and
    # the error would appear only once vLLM built an engine inside a job.
    #
    # To reconsider: the cluster needs eight or more H100-class cards, or vLLM
    # needs a release carrying both the architecture and Engram offload. Neither
    # is true today. A hosted endpoint would serve it, at the cost of the pinned
    # revision and the offline compute node this whole store depends on.
    deepseek)
      VLLM_MODEL_ID="${VLLM_MODEL_ID:-deepseek-ai/DeepSeek-V4-Flash-0731}"
      VLLM_MODEL_REVISION="${VLLM_MODEL_REVISION:-7872f01b1d1fe23eabc4c98b48bffcef5a386062}"
      VLLM_REASONING_PARSER="${VLLM_REASONING_PARSER:-deepseek_v4}"
      VLLM_REASONING_EFFORT="${VLLM_REASONING_EFFORT:-max}"
      VLLM_REASONING_LEVELS="${VLLM_REASONING_LEVELS:-low,high,max}"
      VLLM_REASONING_LOCATION="${VLLM_REASONING_LOCATION:-request}"
      ;;
    gemma)
      VLLM_MODEL_ID="${VLLM_MODEL_ID:-google/gemma-4-31B-it}"
      VLLM_MODEL_REVISION="${VLLM_MODEL_REVISION:-842da3794eaa0b77d5f08bae87a17459d91ff475}"
      VLLM_REASONING_PARSER="${VLLM_REASONING_PARSER:-gemma4}"
      VLLM_REASONING_EFFORT="${VLLM_REASONING_EFFORT:-high}"
      # Gemma has a boolean switch, not graded reasoning effort.
      VLLM_REASONING_LEVELS="${VLLM_REASONING_LEVELS:-low,high}"
      VLLM_REASONING_LOCATION="${VLLM_REASONING_LOCATION:-enable_thinking}"
      ;;
    *) echo "ERROR: unknown UNSC_ANNOTATION_MODEL '$profile' (qwen, qwen4, deepseek, gemma)." >&2; exit 2 ;;
  esac
  # The server environment is chosen when this file is sourced; a profile set
  # only afterwards would serve qwen4 from the pinned vLLM, which cannot load it.
  if [[ "$profile" == qwen4 && "$VLLM_REQUIREMENTS" == requirements-vllm.txt ]]; then
    echo "ERROR: qwen4 cannot be served by requirements-vllm.txt; set" \
      "UNSC_ANNOTATION_MODEL=qwen4 before sourcing env.sh." >&2
    exit 2
  fi
  # Jobs share GPU nodes. On one fixed port a second job's server could not
  # bind, and its readiness check found the first job's server instead: on
  # 2 November 2026 Gemma's batches asked Qwen's server for Gemma, and two Qwen
  # batches lost requests when the server they had borrowed shut down. Each
  # job takes a port of its own, and submit_annotate.sh refuses one in use.
  VLLM_PORT="${VLLM_PORT:-$((8000 + ${SLURM_JOB_ID:-0} % 1000))}"
  VLLM_MAX_MODEL_LEN="${VLLM_MAX_MODEL_LEN:-131072}"
  # Match the four-request annotation workload, rather than vLLM's 1024-slot
  # GPU default, which exceeds this hybrid model's available Mamba cache.
  VLLM_MAX_NUM_SEQS="${VLLM_MAX_NUM_SEQS:-4}"
  if [[ ! "$VLLM_MAX_NUM_SEQS" =~ ^[1-9][0-9]*$ ]]; then
    echo "ERROR: VLLM_MAX_NUM_SEQS must be a positive integer." >&2
    return 2
  fi
  VLLM_TENSOR_PARALLEL_SIZE="${VLLM_TENSOR_PARALLEL_SIZE:-1}"
  VLLM_QUANTIZATION="${VLLM_QUANTIZATION:-none}"
  VLLM_TRUST_REMOTE_CODE="${VLLM_TRUST_REMOTE_CODE:-0}"
  VLLM_LANGUAGE_MODEL_ONLY="${VLLM_LANGUAGE_MODEL_ONLY:-0}"
  VLLM_GPU_MEMORY_UTILIZATION="${VLLM_GPU_MEMORY_UTILIZATION:-0.90}"
  VLLM_TEMPERATURE="${VLLM_TEMPERATURE:-0.0}"
  VLLM_TOP_P="${VLLM_TOP_P:-1.0}"
  VLLM_BASE_URL="${VLLM_BASE_URL:-http://127.0.0.1:$VLLM_PORT/v1}"

  # FlashInfer builds its sampling kernel with nvcc the first time it is asked
  # for one. The compute nodes carry a driver and no CUDA toolkit, so that build
  # fails at engine start and takes the server with it. Loading a cuda module
  # would fix the symptom and introduce a worse problem: the kernel a run used
  # would then be compiled on the node, by a toolkit named in no manifest, and a
  # run has to be reproducible from its own record. vLLM's own sampler is pure
  # PyTorch, comes from the pinned wheels, and cannot change the annotations
  # here in any case — the profiles all serve at temperature 0.0 and top_p 1.0,
  # where the decision is an argmax rather than a sample.
  export VLLM_USE_FLASHINFER_SAMPLER="${VLLM_USE_FLASHINFER_SAMPLER:-0}"

  # Same failure, a different library. For an FP8 mixture-of-experts checkpoint
  # vLLM reaches for DeepSeek's `deep_gemm`, which also builds its kernels with
  # nvcc on first use and so also dies on a node that has a driver and no CUDA
  # toolkit. Forcing 0 selects vLLM's built-in FP8 path from the pinned wheels.
  #
  # Qwen and Gemma are bf16 and never ask for it. The profiles it protects are
  # `qwen4`, an FP8 MoE checkpoint and the first FP8 model served here, and
  # `deepseek`, FP8 with FP4 experts. The failure was found on this cluster by
  # the sibling `festus-transcribe` repository, and it is set so that this
  # repository's first FP8 job does not rediscover it.
  export VLLM_USE_DEEP_GEMM="${VLLM_USE_DEEP_GEMM:-0}"

  export VLLM_MODEL_ID VLLM_MODEL_REVISION VLLM_REASONING_PARSER
  export VLLM_REASONING_EFFORT VLLM_REASONING_LOCATION VLLM_PORT
  export VLLM_REASONING_LEVELS
  export VLLM_MAX_MODEL_LEN VLLM_TENSOR_PARALLEL_SIZE VLLM_QUANTIZATION
  export VLLM_MAX_NUM_SEQS VLLM_TRUST_REMOTE_CODE VLLM_LANGUAGE_MODEL_ONLY
  export VLLM_GPU_MEMORY_UTILIZATION VLLM_BASE_URL
  export VLLM_TEMPERATURE VLLM_TOP_P
}

# Match the thread pools to what Slurm actually granted. Left alone, OpenMP and
# BLAS size themselves from the number of cores on the *node* (64+ here), which
# on a shared node means dozens of threads fighting over 8 allocated cores —
# UMAP and NMF get slower, not faster.
set_threads() {
  local n="${SLURM_CPUS_PER_TASK:-${UNSC_THREADS:-4}}"
  export OMP_NUM_THREADS="$n" MKL_NUM_THREADS="$n" OPENBLAS_NUM_THREADS="$n"
  export NUMEXPR_NUM_THREADS="$n" TOKENIZERS_PARALLELISM=false
  echo "==> threads: $n"
}

# Copy a job's outputs to backed-up storage. Jobs write under /workdir, which is
# NOT backed up and purges after 60 days (/scratch after 10). Embeddings and
# topic tables are small next to the corpus, so /home is a safe durable home for
# them. Set UNSC_ARCHIVE=off to disable, or to a path to choose where.
archive_outputs() {
  local src="$1"
  local root="${UNSC_ARCHIVE:-$HOME/unsc-archive}"
  local dest
  dest="$root/$(basename "$src")"
  [[ "${UNSC_ARCHIVE:-}" == "off" || "${UNSC_ARCHIVE:-}" == "none" ]] && return 0
  [[ -d "$src" ]] || return 0
  mkdir -p "$dest" 2>/dev/null || { echo "WARN: cannot create archive dir $dest" >&2; return 0; }

  # /home is a 15 GB quota shared with everything else the account does, and it
  # fills. A copy that runs it to zero does not just lose the archive: it breaks
  # the next `rsync`, the next `git`, and the next job to write a log. Check
  # first, and decline loudly rather than filling the disk.
  local need avail
  need="$(du -sk "$src" 2>/dev/null | cut -f1)"
  avail="$(df -Pk "$root" 2>/dev/null | awk 'NR==2 {print $4}')"
  if [[ -n "$need" && -n "$avail" ]] && (( need + 262144 > avail )); then
    echo "WARN: not archiving $(basename "$src") — needs $((need / 1024)) MB, $((avail / 1024)) MB free on $root" >&2
    echo "      results remain at $src (on purgeable storage — fetch them)" >&2
    echo "      free space, or set UNSC_ARCHIVE to somewhere larger, or =off" >&2
    return 0
  fi
  # -rt, not -a: copy contents and mtimes for incremental skips, without trying
  # to preserve owner/group/perms — those fail on NFS and return non-zero even
  # when the data copied fine. Always return 0; a best-effort archive must never
  # fail the job, which runs under `set -e`.
  if command -v rsync >/dev/null 2>&1; then
    rsync -rt "$src"/ "$dest"/ || echo "WARN: archive rsync exit $? (results still on $src)" >&2
  else
    cp -r "$src"/. "$dest"/ || echo "WARN: archive cp failed (results still on $src)" >&2
  fi
  echo "==> archived $src -> $dest"
  return 0
}

# Report the GPU a job actually landed on, into the Slurm log. When an embedding
# run has to be explained months later, "which card, which driver" is the first
# question, and fp16 matrix products are not bit-identical across architectures.
report_gpu() {
  command -v nvidia-smi >/dev/null 2>&1 || { echo "==> no nvidia-smi (CPU node)"; return 0; }
  nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader || true
}
