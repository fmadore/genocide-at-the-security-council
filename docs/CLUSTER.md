# Running the GPU steps on the Bayreuth cluster

Steps 00–05, 08, 09, 11 and 12 run on a laptop. Steps **06 (embeddings)**,
**07 (the topic comparison)** and **14 (model annotation)** use **festus**, the
cluster of the Bayreuth Centre for High Performance Computing (BZHPC), whose GPU
nodes are reachable with an ordinary university account — no separate HPC
registration, and no data leaves the university.

The harness here is a trimmed adaptation of the one in the private
`AM-Digital-Research-Environment/festus-transcribe` repository: same `env.sh`
pattern, same login-node-downloads / compute-node-offline split, same
archive-off-scratch habit. What differs is that this pipeline reads a parquet
corpus rather than a folder of media, so there is no job array — one GPU
finishes the corpus in about 25 minutes.

## Nothing identifying is committed

The repository contains no account name, no hostname, no home directory and no
key. **This repository is public**, so that is no longer a precaution against a
future mistake — it is the current state of a published record, and every commit
from here on is published the moment it is pushed.

| Where it belongs | What |
|---|---|
| `~/.ssh/config` on your own machine | the login host, your account, your key |
| `.env` (git-ignored; copy `.env.example`) | your paths on the cluster |
| `$USER`, resolved at runtime | every path the scripts build |

Every script addresses the cluster through an ssh **alias**, so the host appears
once, in a file that is not in git:

```
Host festus
    HostName <the cluster login host>
    User     <your university account>
    IdentityFile ~/.ssh/<your key>
    IdentitiesOnly yes
```

If you call the alias something else, set `UNSC_SSH` in `.env`.

`tests/test_privacy.py` fails the build if an account id, a `user@host` string
or an absolute home directory appears in a tracked file. It is a cheap check
against the obvious mistake — pasting a working command into the documentation.

## What runs where

| Step | Where | Environment | Why |
|---|---|---|---|
| `00_fetch_data.py` | login node | locked | needs the internet; compute nodes have none |
| `01`–`03` | `submit_corpus.sh`, CPU | locked | builds the parquet the other steps read |
| `download_models.sh` | login node | extras | prefetches weights; jobs then run offline |
| `06_embed.py` | `submit_embed.sh`, 1 GPU | extras | 16 min for the corpus on an H100 |
| `07_topics.py` | `submit_topics.sh`, CPU | extras | NMF/UMAP/HDBSCAN are not GPU work |
| `10_lemmatise.py` | `submit_lemmas.sh`, CPU | extras | spaCy parallelises over processes |
| `download_annotation_model.sh` | login node | vLLM | prefetches one pinned checkpoint |
| `14_llm_annotate.py` | `submit_annotate.sh`, GPU | locked + client overlay; vLLM server | interprets occurrences through loopback; a Mistral run needs no cluster ([scripts/README.md](../scripts/README.md)) |
| `04`, `05`, `08`, `09`, `11`, `12` | anywhere | locked | unchanged; a laptop is fine |

Asking for a GPU that will sit idle means queueing behind everyone who needs
one, so 07 and 10 deliberately do not request one.

### Three environments, and why

`setup_env.sh` builds all three.

**Locked** (`/workdir/$USER/unsc/venv`) is `requirements.lock` installed with
`--require-hashes`, and nothing else. Everything that produces a published figure
runs here, so those artefacts come from exactly the environment CI validates.

**Extras** (`/workdir/$USER/unsc/venv-extras`) is `requirements.txt` plus
`requirements-cluster.txt`, resolved freely. It has to be free: `umap-learn`
needs `numba`, and no `numba` release yet supports the numpy version the lock
pins. Installed into one shared environment, pip resolves that by silently
downgrading numpy — and the corpus would then be built by an environment that no
longer matches its own reproducibility record. Splitting them means an optional
step can never move the pinned pipeline.

The consequence is visible and intended: a manifest from step 06 or 10 will name
a different numpy from one written by step 01. `setup_env.sh` prints the
differences when it finishes, and every run records its own resolved versions.
Lift the split when numba catches up — nothing else depends on it.

**vLLM** (`/workdir/$USER/unsc/venv-vllm`) contains only the pinned inference
server and the Torch stack it resolves. It cannot modify either analytical
environment. Step 14 itself uses the locked interpreter plus an OpenAI protocol
client installed into a separate target directory; only JSON crosses between
that process and vLLM. New run manifests record both sides.

## Model annotation

### Independent batches for future models

Keep the running unbatched Qwen run unchanged. For the second model, create a
fixed plan, then use a Slurm array. Each task owns a distinct run directory;
the array concurrency cap controls simultaneous jobs, not requests per GPU.
Each task still runs its model-specific reasoning probe before annotation.

```bash
python scripts/annotation_batches.py plan --size 250 --output data/interim/second-model-plan.json
# For the current 4,576-speech population the command prints indices 0-18.
# Qwen example: at most two single-H100 tasks concurrently.
UNSC_ANNOTATION_MODEL=qwen UNSC_RUN_ID=second-model-v3 \
  UNSC_BATCH_PLAN=data/interim/second-model-plan.json \
  sbatch --array=0-18%2 --partition=GPU --gres=gpu:h100:1 \
  scripts/cluster/submit_annotate.sh
```

Choose the actual model profile and GPU resources together. The configured
DeepSeek profile needs four H100s per task and tensor parallelism four:
use `UNSC_ANNOTATION_MODEL=deepseek VLLM_TENSOR_PARALLEL_SIZE=4`,
`--gres=gpu:h100:4`, and initially `%1`. Two or three concurrent tasks require
enough GPUs for two or three full model replicas; sharding does not reduce
the memory needed for model weights. Complete its serving smoke first.

The plan distributes corpus-ordered speeches across batches, contains every
speech exactly once, and is bound into each run's identity. Do not regenerate
it during a run. A timeout preserves completed responses. Resubmit only the
unfinished array indices with the same base run ID, plan and model settings
(for example `--array=3,7%2`); never submit a second writer for a live index.
An incomplete batch retries unfinished speeches on resume, including rejected
responses. A completed batch is immutable and must not be resubmitted.

`retry_batches.sh` does that resubmission from the login node, with the checks
built in. For the Gemma run:

```bash
bash scripts/cluster/retry_batches.sh --model gemma --gpus 2 \
  --run-id 2026-09-09-gemma4 --plan data/interim/gemma-plan.json \
  --indices 3,7 --smoke 2026-09-09-gemma4-smoke
```

It submits `submit_annotate.sh` as an array over the given indices, at most two
at a time (`--concurrent`), with `--gres=gpu:h100:<gpus>`, the tensor-parallel
size set to the same number, and `--mem-per-gpu=128G`. Before queueing anything
it refuses an index outside the plan, a batch whose manifest already says
`complete`, and, with `--smoke`, a smoke record that is not complete or that
served a different model, card count, tensor-parallel size or context length,
which is the comparison the smoke gate below says to make by hand. `--dry-run`
runs the checks and prints the `sbatch` line. Every option also has an
environment variable; `--help` lists them.

The Gemma array and its retry of 24 September 2026 (job 782721) ran through a
wrapper kept only in the cluster workspace, which `/workdir` purges after 60
days without writes. It was recovered from the 7 October backup of that
workspace: it hard-coded the run id, plan and profile, and checked only the
smoke's `status`, inside each task. `retry_batches.sh` is that wrapper with the
run passed in and the checks moved before submission.

Check each batch manifest's `status`, not just Slurm's exit code: a pass can
end normally while recording rejected speeches. After every batch completes,
assemble a new run:

```bash
python scripts/annotation_batches.py merge \
  --plan data/interim/second-model-plan.json \
  --output model_annotations/genocide/runs/second-model-v3 \
  model_annotations/genocide/runs/second-model-v3-batch-*
```

Assembly checks identities, settings, exact population coverage and duplicate
occurrences. It rejects incomplete, missing or overlapping batches. Original
shards remain untouched; the merged manifest retains their hashes, usage,
validation counters and probe hashes. The assembled run is for downstream
review, not for resuming inference. Publication still requires explicit run
selection and research review.

**A speech that never gets an acceptable answer.** Some speeches fail the same
way on every pass. At temperature 0 the model gives nearly the same answer each
time, so another retry only spends GPU time, and forcing an answer would change
the instrument: a larger output allowance, or looser validation. Such a speech
can be left out, but only by naming it:

```bash
python scripts/annotation_batches.py merge \
  --plan data/interim/gemma-plan.json \
  --output model_annotations/genocide/runs/2026-09-09-gemma4 \
  --accept-gap SC07155-01-013 --accept-gap SC09241-02-044 --accept-gap SC03203-01-007 \
  <batch directories>/2026-09-09-gemma4-batch-*
```

A named speech must still be unanswered in its batch, and the batch must have
recorded a failure for it. A batch with any other speech outstanding is still
refused, and so is a named speech that was in fact answered. The merged manifest
reads `status: partial`, counts the gaps in `parse_failures` and lists each in
`gaps`, with its batch, its occurrences and the last failure recorded for it.
Every gap is also recorded by hand in `docs/VALIDATION.md` §7.

**A run older than the lexicon.** The merge reads the current corpus. When the
lexicon has since declared a widening of the term (`widened_since`), the plan's
population is a subset of today's, and the run is merged over the population it
was asked about. The occurrences the widening added are a known gap, which step
15 reports. An occurrence the plan names that no longer exists still refuses the
merge. The Gemma run was asked under lexicon 7 and merged under lexicon 8.

### Topping up a run carried over from v5.0

The September Qwen and Gemma runs (`2026-09-08-qwen-131k`, `2026-09-09-gemma4`)
were asked about corpus v5.0. `tools/carry_over_runs.py` carries their labels to
v6.0 where the text around each occurrence is unchanged
(`model_annotations/genocide/carry_over.json`): 3,764 of the 4,576 speeches keep
Qwen's labels, 3,795 keep Gemma's. The other speeches, 812 and 781, were asked
again in a top-up: a plan over only the speeches the run does not cover in full.
Each top-up ran as four batches on Festus, and on 3 November 2026 they were merged
with the carried rows into `2026-11-03-qwen-131k` (complete) and
`2026-11-03-gemma4` (seven documented gaps), both published; the
batch directories are not committed. The steps below are how it was done, and
how a later top-up would be done.

```bash
python scripts/annotation_batches.py plan --size 250 \
  --top-up 2026-09-08-qwen-131k --output data/interim/qwen-topup-plan.json
# Prints how many speeches the run covers in full, then the batches:
# 812 speeches make four, indices 0-3.
UNSC_ANNOTATION_MODEL=qwen UNSC_RUN_ID=qwen-v3-topup \
  UNSC_BATCH_PLAN=data/interim/qwen-topup-plan.json \
  sbatch --array=0-3%2 --partition=GPU --gres=gpu:h100:1 \
  scripts/cluster/submit_annotate.sh
```

The plan records the checksums of the run's `annotations.jsonl` and of the
carry-over table, so that it cannot be read against a different run. Gemma is
topped up the same way, with `--top-up 2026-09-09-gemma4` and its own profile
and cards; `retry_batches.sh` takes a top-up plan like any other. When every
batch is complete, merge them with the run they complete:

```bash
python scripts/annotation_batches.py merge \
  --plan data/interim/qwen-topup-plan.json \
  --carry model_annotations/genocide/runs/2026-09-08-qwen-131k \
  --output model_annotations/genocide/runs/<new run id> \
  model_annotations/genocide/runs/qwen-v3-topup-batch-*
```

The carried run's rows stand for every speech outside the plan, and must cover
each of them in full; its rows for speeches inside the plan are superseded by the
batches'. The merge refuses a carried run that asked a different instrument
(model, prompt, referent list, schema or reasoning effort) or served the model
differently (revision, quantisation, sampling, reasoning settings, output limit,
context length or reasoning parser); the vLLM version and the hardware may
differ. `--accept-gap` works as above. The merged manifest names the carried run,
its checksums and the rows taken from it under `carried`; its `requests`, `usage`
and `passes` are the batches' alone.

The server binds `127.0.0.1`, uses weights prefetched at an immutable Hugging
Face revision, and runs offline on the compute node. No API key is involved.

```bash
# Login node: install only the annotation environments when the corpus is
# already prepared. Use setup_env.sh instead on a new cluster account.
bash scripts/cluster/setup_annotation_env.sh
UNSC_ANNOTATION_MODEL=qwen bash scripts/cluster/download_annotation_model.sh

# A bounded smoke writes only under data/interim/. Qwen's bf16 checkpoint needs
# an H100; the annotation profile remains identical to the eventual corpus run.
UNSC_ANNOTATION_MODEL=qwen UNSC_RUN_ID=2026-09-04-qwen-smoke \
  UNSC_LIMIT=12 UNSC_SMOKE=1 sbatch --partition=GPU --gres=gpu:h100:1 \
  --time=02:00:00 scripts/cluster/submit_annotate.sh

# Interactive serving, when inspecting requests through an SSH tunnel.
UNSC_ANNOTATION_MODEL=qwen sbatch scripts/cluster/serve_annotation.sh
```

`qwen` and `gemma` (Google Gemma 4 31B IT) are the two profiles that have run. `deepseek` is retained as an unused optional profile.
Gemma uses `enable_thinking=true`, not a graded reasoning-effort ladder:
the probe aliases `low` to off and `high` to on, and the runtime records the
actual boolean parameter. This follows the pinned template and the
[official Gemma model card](https://huggingface.co/google/gemma-4-31B-it#2-thinking-mode-configuration).
The Gemma run uses two H100s per task for context/cache headroom, with at most
two simultaneous batch tasks. Its smoke must pass before the array starts.

**A smoke gate reads the manifest's `status`, and nothing about the hardware.**
So a smoke run on different cards, at a different context length or with a
different tensor-parallel size, satisfies the gate exactly as a matching one
does, and the array then starts having validated a configuration it will not
use. That is a plausible mistake rather than a hypothetical: the L40 partitions
are usually idle while `GPU` is contended, which makes moving a stuck smoke
there tempting. If a smoke is run on other hardware to learn whether a model
fits at all, give it its own run id and treat it as reconnaissance; the gating
smoke is the one that ran the profile the corpus run will use. The manifest
records `gpu_model`, `gpu_count`, `max_model_len` and `tensor_parallel_size`,
so the two are always distinguishable after the fact — compare them before
reading an array as gated.
The common temperature/top-p settings remain fixed for comparison with Qwen;
they differ from Google's general sampling recommendation, which is recorded
as a comparison-design choice rather than silently changing the instrument.
Their revisions and reasoning placements live in
`scripts/cluster/env.sh`. `submit_annotate.sh` traps every exit path and stops
the server, so cancellation cannot leave a process holding the GPU. Before it asks the corpus,
the job runs the selected profile's reasoning ladder over the same three speeches and writes
`data/interim/model_annotation_probes/<run-id>/probe.json`. Identical resumed jobs reuse a
passed probe; a flat ladder stops in words before a corpus row is written.

The client allows one hour per response. At the observed H100 decode rate,
the largest 65,536-token output allowance can take more than 15 minutes;
the transport timeout must not prematurely cut off maximum reasoning.

The server explicitly sets `--max-num-seqs` from `VLLM_MAX_NUM_SEQS` (default 4),
matching the annotation client's usual concurrency. On 8 September, job 760377
failed during startup because vLLM chose 1,024 sequences while the hybrid Qwen
model had only 311 available Mamba cache blocks. The bounded setting preserves
the configured context and 0.90 GPU-memory fraction. Both serving entry points
use it, and new runtime records include it. Increase it only after checking
cache capacity on the target hardware; existing run identities must not silently
absorb a changed serving configuration.

The default context is now 131,072 tokens. A pinned-tokeniser audit of all 4,133
current genocide-bearing speeches on 8 September found a maximum of 79,392
tokens for prompt plus the full requested output allowance. The former 65,536
window rejected the second probe speech before generation. The H100 reported
271,610 cache-token capacity. No speech or output allowance was shortened.

### Festus operating guidance checked on 8 September 2026

The [Festus system guide](https://www.hpc.uni-bayreuth.de/clusters/festus/)
and [GPU example](https://www.hpc.uni-bayreuth.de/material/example_jobs/pytorch_gpu/)
confirm `--partition=GPU --gres=gpu:h100:1` and the `python/3.12.4` module.
Use `python3` after loading the module, or the explicit activated venv interpreter;
the system `python` command alone is not a reliable module selector. The annotation
preflight uses `$VENV/bin/python3`. The live GPU partition reports a 24-hour limit.

Before submission, run the offline preflight with the annotation environment:

```bash
source scripts/cluster/env.sh
load_python
activate_annotator
configure_annotation_model
"$VENV/bin/python3" scripts/preflight_annotation.py
```

It rejects the retired corpus by row count and schema, verifies SDK call compatibility
and adapter body preservation without network access, and checks cached model shards. It does not certify model
accuracy or weight hashes. The batch script repeats it before starting vLLM.
Package and vLLM compilation caches default to `/workdir` beside the serving venv,
with `PIP_CACHE_DIR` and `VLLM_CACHE_ROOT` overrides. The server subprocess removes
the client overlay from `PYTHONPATH` before activating its own environment.

### The four jobs that failed at zero elapsed time, and what it was

On 4 and 5 September 2026 four annotation jobs failed the same way: `748010` never started,
`748011` and `748012` were allocated on `dev`, and `748013` waited fifteen hours for an H100
on `GPU`. Each ended with its batch step `CANCELLED` at `00:00:00` elapsed and no output file
anywhere on the filesystem.

An earlier revision of this document read that as a partition or node-startup failure. **It
was not.** On 7 September `df -h ~` reported `/home` at **15 G of 15 G, 0 available**. The
job's own log is `logs/annotate-%j.out`, which lives on `/home`; Slurm creates it *before* it
runs the first line of the script, and when it cannot, it cancels the batch step and records
an empty allocation. The absence of the log was not a symptom to be explained around — it was
the whole diagnosis, and it pointed at the quota this document already warns about two
sections below.

The lesson is cheap to state and was expensive to miss: **a job that fails at zero elapsed
time with no log is a filesystem problem until proved otherwise.** Read `df -h ~` before
reading anything about Slurm, the partition, vLLM or the model. Nothing in these four failures
is evidence about any of them, and the `dev`/L40 path remains untested rather than suspect.

Clearing `~/.cache/pip` recovered 5.1 G and returned `/home` to 71%. Job `760172` was then
submitted with the H100 command above and queued normally.

## The cluster, as it actually is

Verified with `sinfo` and `module avail` on **9 August 2026**, the partition
availability re-checked on **10 August 2026**, and the table below re-checked
on **16 September 2026**. These change; re-check before assuming.

```bash
sinfo -o "%20P %10G %12N %10l %6D %t"
```

| Partition | GPUs | `--gres=` | Time limit | Usable by this account |
|---|---|---|---|---|
| `GPU` | 4× H100 on one node, plus a second node of 4× MI210 | `gpu:h100:N` | 24 h | yes |
| `normal` (default) | L40, L40S, MI210 — plus many CPU-only nodes | `gpu:l40:N`, `gpu:l40s:N` | 24 h | yes |
| `dev` | up to 2× L40, one CPU node | `gpu:l40:N` | 90 min | yes |
| `edu` | L40S | `gpu:l40s:N` | 4 h | **no** — rejected as an invalid account/partition combination |
| `znver5` | none, 128 CPU cores | — | — | **no** — `AVAIL: drain` |

Two corrections from the September re-check: `edu` advertises four hours rather
than the 24 recorded in August, and `GPU` is not an H100-only partition — it
also holds a node of four MI210s. Asking for `gpu:h100:N` keeps a job off the
AMD node, so every command in this document is unaffected, but `--gres=gpu:N`
without a type would not be.

**Idle is still not available, and the reverse also holds.** On 16 September
2026 the single H100 node was running one job on one card, with three cards,
107 cores and most of 2 TB of memory free, while a two-card annotation job had
been queued behind it for a week. The queue is hidden by `PrivateData`, so the
scheduler's `Priority` and the node's `PLANNED` flag are the only visible signs
that it is being held for someone else's pending job. Fair share carries twenty
times the weight of queue age here (`PriorityWeightFairShare = 20000` against
`PriorityWeightAge = 1000`), so waiting does not by itself win the node back.
At the same moment eight L40 and L40S cards across `normal`, `dev` and `edu`
sat entirely idle. Those are 48 GB cards without NVLink, so they are not a
drop-in substitute for an H100 pair, but they are worth pricing before assuming
a model must wait for `GPU`.

**That price has now been measured, and the answer is no.** A reconnaissance
run of Gemma 4 31B IT on two L40s (job 778579, `dev`, 16 September 2026) served
the full 131,072-token context and passed its reasoning ladder, so the route
works. The cost is what makes it unattractive:

| | Two L40 (measured) | Two H100 (measured) |
|---|---|---|
| Weights, per card | 30.5 GiB | 30.38 GiB |
| KV cache left | 9.0 GiB | 39.63 GiB |
| KV cache, in tokens | 161,380 | 445,969 |
| Requests held at full context | 1.23x | 3.40x |
| Measured rate | 2.9 min/speech | ~45 s/speech |

The H100 column was estimated when this table was first written and has since
been measured on job 780174. Two of those estimates were wrong and are corrected
above: the pair holds 3.40 requests at full context, not "comfortably the
configured four" the profile asks for, and its KV cache is 2.8 times the L40
pair's in tokens, not the nine times estimated. The verdict is unchanged — 3.40x
against 1.23x, and 45 seconds per speech against 2.9 minutes, is still decisive —
but the margin is smaller than this table used to claim.

One figure does not reconcile and is left standing as a question. The two token
counts are each consistent with their own reported concurrency, so both are
trustworthy; the memory figures are not consistent with them. The same model at
the same tensor-parallel size works out to 58.5 KiB per token on the L40 pair and
93.2 KiB per token on the H100 pair. The L40 memory figure was read from the
recon log rather than measured, and is the more likely of the two to be wrong.
It matters only if a future card is priced from GiB rather than from tokens.

At that rate a 250-speech batch takes about 12 hours, which does fit the
24-hour wall, and the whole corpus about four days at two tasks at a time. The
cards are slower per token *and* cannot keep four speeches in flight, so the
loss compounds. Weighed against a `GPU` queue measured in days rather than
weeks, the annotation profiles stay on H100s. Re-run this experiment only if
the H100 node is lost for longer than a corpus pass would take.

A caution on the estimates that led here: `--test-only` predicted a four-day
wait for a CPU job on `normal` that in fact started within the minute. Treat
its start times as a lower bound on pessimism, not a forecast.

**The two-card wait had a cause, and it was memory, not fair share.** The
paragraph above reads those idle cards as a node being held for someone else's
pending job. That reading was at best incomplete. The `GPU` partition sets
`JobDefaults=DefCpuPerGPU=28,DefMemPerGPU=515929` — 515,929 MB per card, which
is the node's entire memory divided across its four GPUs. A job asking for
`--gres=gpu:h100:2` is therefore charged **half the node's RAM**, about
1,008 GiB, and `--mem=128G` on the submit line does not reduce it: Slurm
recorded `MemPerTres=gpu:515929` for smoke job 768786 and disregarded the
smaller request. Two free H100s are not enough to place such a job. Half the
node's memory has to be free at the same moment.

That is what held Gemma. Smoke job 768786 became eligible when the Qwen
continuation finished on 14 September at 09:32, and had still not started on
18 September at 07:00 — three days and twenty-one hours, with `StartTime=Unknown`
throughout. At that moment the node had two of its four H100s free and 99 of its
112 cores idle, but only about 487 GiB unallocated against the 1,008 GiB the job
was charged.

Resubmitted as job 780174 with `--mem-per-gpu=128G` — 256 GiB in total, roughly
four times the 61 GiB checkpoint — the same script, on the same partition,
asking for the same two cards, started **within seconds**.

| | As submitted (768786) | Corrected (780174) |
|---|---|---|
| Memory on the submit line | `--mem=128G` | `--mem-per-gpu=128G` |
| Memory Slurm charged | ~1,008 GiB | 256 GiB |
| Share of the node's RAM | one half | one eighth |
| Wait before starting | 3 d 21 h, no estimate | seconds |

So: **always pass `--mem-per-gpu` explicitly on `GPU`.** A plain `--mem` is
overridden there without warning, and the difference decides whether a job waits
for days or starts at once. This also explains why the Qwen runs were scheduled
without trouble — they asked for one card, so the default charged them a quarter
of the node rather than a half.

`submit_annotate.sh` and `serve_annotation.sh` now carry
`#SBATCH --mem-per-gpu=128G` themselves, in place of the `--mem=96G` that the
partition ignored, so every annotation command in this document gets it without
saying so: `--gres=gpu:h100:2` on the sbatch line becomes 256 GiB by itself. To
change the amount, pass `--mem-per-gpu` on the sbatch line, not `--mem`. Other
jobs on `GPU` still need it said: `submit_embed.sh` asks for its one card with a
plain `--mem`, which the partition turns into a quarter of the node.

There is no lowercase `gpu` partition. The default model needs one card of any
of these; `GPU` is requested in `submit_embed.sh` for speed, but an L40 on
`normal` works and usually starts sooner.

**The last two columns matter more than they look.** On 10 August 2026 `normal`
was fully allocated — 9,408 of 9,408 cores — and a 16-core CPU job queued there
was scheduled to start **two weeks later**, while `edu` and `znver5` sat
completely idle. Idle is not the same as available: `edu` refuses this account,
and `znver5` is administratively down. That leaves `dev` as the only partition
that can start a job promptly when `normal` is saturated, at the cost of a
90-minute wall.

Ask before waiting:

```bash
squeue --me -j <jobid> --start                  # N/A means Slurm cannot even guess
sinfo -o "%.10P %.10a %.8t %.5D %.14C"          # AVAIL, state, and idle cores
sbatch --partition=<p> --test-only <script>     # where would this actually land
```

`--test-only` answers "if this partition ran it, when" — it is not a promise
that the partition will run anything. It happily estimated a start time on
`znver5`, which is down; the `AVAIL` column in `sinfo` is the one that decides.
A job submitted to a down partition sits in `PENDING (PartitionDown)` forever
rather than failing, so it is worth reading the reason in `squeue` after
submitting rather than assuming a queued job is a waiting one.

**Storage.** Festus documents `/workdir` and `/scratch` as purgeable and unbacked.
Keep a separate durable copy of results and verify the account's home backup policy.

| Path | Size | Lifetime | Backed up | Used for |
|---|---|---|---|---|
| `/home/<n>/<account>` | 10 GB documented; 15 GB observed for this account | permanent | verify account policy | the repository, archived results |
| `/workdir/<account>` | 3 TB | 60 days | no | venv, HF cache, `data/` |
| `/scratch/<account>` | shared, very large | 10 days | no | scratch I/O |

`setup_env.sh` puts both environments, the model cache and `data/` on `/workdir`,
and the submit scripts copy finished outputs back to `~/unsc-archive` when they
succeed. Set `UNSC_ARCHIVE=off` in `.env` to skip that.

**Watch the `/home` quota.** 15 GB is not much once a project keeps a venv there,
and a full `/home` does not fail politely. It truncates the next `rsync` or
`tar`, leaving a repository that is half old and half new, and it kills every
submitted job at zero elapsed time, because Slurm opens `logs/annotate-%j.out`
on `/home` before it runs a line of the script. Four jobs were lost to that in
September 2026 and misread as a partition fault; the account above is worth
reading before debugging a job that produced no log. `archive_outputs`
therefore checks free space and declines with a warning rather than filling the
disk, and `push_code.sh` verifies its transfer arrived instead of assuming. If
either complains:

```bash
ssh festus 'df -h ~; du -sh ~/* ~/.[a-z]* | sort -rh | head'
```

`~/.cache/pip` is usually the easiest several gigabytes to reclaim — it is a
download cache, and pip refills it as needed.

`data/` inside the repository is made a **symlink** to `/workdir/$USER/unsc/data`
rather than being relocated by an environment variable. `lib/paths.py` resolves
everything relative to the repository root and `lib/artifacts.py` records
provenance paths relative to it; a symlink keeps both true, where a
`UNSC_DATA=/workdir/...` override would make `describe_file` raise on every
manifest it wrote.

**Python.** `module -t avail python` currently offers 3.10.20, 3.12.4 and
3.13.3. The repository targets 3.12 (`pyproject.toml`), which is what
`env.sh` loads. Override with `UNSC_PYTHON_MODULE` in `.env`.

## Setup, once

```bash
bash scripts/cluster/push_code.sh
```

Run it again after every change. It copies the working tree, then deletes on
the cluster the files under `scripts/`, `tests/` and `tools/` that no longer
exist here, so a removed module cannot linger there; nothing outside those
three directories is ever deleted, so data, logs, notes and model runs written
on the cluster are safe.

Then on the cluster:

```bash
cd ~/genocide-at-the-security-council
cp .env.example .env          # edit if the defaults do not suit
bash scripts/cluster/setup_env.sh
```

That creates the venv on `/workdir`, installs `requirements.lock` with hashes
plus the GPU extras, links `data/`, and prints what torch can see.

Then fetch the corpus and the weights — both need the internet, so both run on
the login node:

```bash
make raw                                   # 00: fetch, or MD5-verify, the pinned corpus
bash scripts/cluster/download_models.sh
```

The step order is the repository's `Makefile`, which the batch scripts below call into
(`make cluster` is 06, 07 and the lemma re-run of 05, in dependency order); it is not
copied here.

## Running

```bash
sbatch scripts/cluster/submit_corpus.sh    # 01-03, CPU
sbatch scripts/cluster/smoke.sh            # 45 min on dev: proves the GPU path
sbatch scripts/cluster/submit_embed.sh     # 06, one GPU
sbatch scripts/cluster/submit_topics.sh    # 07, CPU
sbatch scripts/cluster/submit_lemmas.sh    # 10, CPU
```

Step 10 builds a lemma layer so that `killing`, `killed` and `kills` share a row
in the lexicometry instead of competing for three. Afterwards, re-run 05 over it:

```bash
UNSC_VOCABULARY=lemma sbatch scripts/cluster/submit_lexical.sh
```

Note which environment that job uses: 05 belongs to the release pipeline, so it
runs **locked**, even though its extra input was produced by the extras
environment. A parquet of strings crosses between the two; an environment does
not.

That writes `data/derived/lexical_lemma/` and leaves `data/derived/lexical/`
alone — the surface tables are what the dashboard reads and what the
`docs/PLAN.md` §1.1 audit is being conducted against. The lexicon itself is never
lemmatised: it matches surface forms, and folding `genocides` into `genocide`
before step 03 would move every published count and restart that audit.

Step 10 now writes a content-validated layer: each row includes a SHA-256 of
the speech body, and the manifest records the tokeniser, schema and parquet
checksum. Steps 05 and 18 reject old, incomplete, altered or misaligned layers.
The older 106,302-speech layer must be regenerated before use on the current
corpus. `--limit` writes a smoke layer and a separate smoke note.

For matched keyness sensitivity, tag only the complete saved comparison:

```bash
python scripts/18_lexical_robustness.py
python scripts/10_lemmatise.py --pairs data/derived/lexical_robustness/pairs.csv --processes 4
python scripts/18_lexical_robustness.py --lemma-layer data/derived/lemmas_matched
```

This CPU workflow needs the spaCy/model dependencies for step 10 only. It writes
`lemmas_matched/` and `lexical_robustness_lemma/`, with the same 3,950 pairs and
token denominators as the surface comparison. A matched layer cannot stand in
for a full-corpus layer. The CSV comparison reports exact type membership and
ranks; `lemma_forms.csv` records every changed surface/lemma pair in the selected
speeches. `lemma_meeting_influence.csv` and `lemma_deletion_effects.parquet`
retain the corresponding meeting-deletion checks for the lemma ranking.
The comparison CSV includes target/control counts before and after lemmatisation
and a `partly_lemmatized` flag for forms with changed and unchanged occurrences.
This exposes potentially misleading residual forms without treating every
context-dependent split as a tagging error.
Both analyses use the same stoplist, and the manifest reports all
observed stopword leaks. For a regenerated full layer, `make robustness-lemma`
runs the comparison using `data/derived/lemmas/`.

Watch with `squeue --me`, and read `logs/embed-<jobid>.out`.

`sinfo` marks some nodes `idle~`, meaning powered down. A job that lands on one
sits in `CONFIGURING` for several minutes with an empty log while the node boots
— the `dev` GPU node is usually in this state, so the smoke test is the run most
likely to look stuck when it is merely waiting. It is not a failure; give it five
minutes before investigating.

`smoke.sh` encodes a few hundred speeches into `data/derived/embeddings_smoke/`.
`06_embed.py` diverts its output whenever `--limit` is set, so a smoke test
cannot overwrite a real run — `artifacts.atomic_directory` replaces its target
wholesale, and the replacement would look exactly like a corpus artefact.

Environment variables override the defaults without editing anything:

```bash
UNSC_MODEL=qwen3-4b sbatch scripts/cluster/submit_embed.sh
UNSC_SAMPLE=40000 UNSC_K=40 sbatch scripts/cluster/submit_topics.sh
```

## Getting results back

Run locally:

```bash
bash scripts/cluster/fetch_results.sh
bash scripts/cluster/fetch_results.sh --watch 643031   # wait for the job first
bash scripts/cluster/fetch_results.sh --what topics
bash scripts/cluster/fetch_results.sh --what run --run 2026-09-09-gemma4
```

By default this pulls `data/derived/embeddings/`, `topics/`, `lemmas/` and
`lexical_lemma/`, and `notes/`. `--what run` pulls one model-annotation run:
`model_annotations/genocide/runs/<run id>` and its raw responses, probes and
smoke record under `data/interim/`, for the id itself and for every
`<run id>-batch-N`. A batch plan under `data/interim/` is named by whoever made
it, so copy that by hand. `/workdir` is not backed up and purges after 60 days,
so pull once a run finishes rather than treating the cluster as storage.

`--watch` polls Slurm from the cluster side, over a single connection, however
long the job runs; the login nodes ban an address for about ten minutes after a
burst of connections, which the old one-connection-every-20-seconds loop risked.
A dropped link is retried after five minutes.

## Choosing a model

`config/embedding_models.yml` is the registry, and it is a hand-edited analysis
input rather than a flag: changing the encoder changes every distance
downstream. It records why each model is there, and why the obvious alternatives
are not — gated repositories cannot be prefetched by an unattended job, and
models needing `trust_remote_code` execute arbitrary code under your cluster
account and are harder to reconstruct from a manifest.

`06_embed.py` asserts the dimensionality the registry declares against the model
that actually loads, and fails rather than writing an artefact that misdescribes
itself.

## What the GPU steps are, and are not

`06` produces vectors. A cosine between two of them says two speeches used
similar language. It is not agreement, influence, or a shared position, and
`docs/PLAN.md` §4 governs what may be built on it.

`07` produces a **comparison and an evaluation, not a release artefact**. Nothing
in `web/` reads `data/derived/topics/`, and `export_web.py` does not know it
exists. `docs/PLAN.md` §4 defers topic modelling until there is a research
question collocates and agenda labels cannot answer; what 07 supplies is the
evidence needed to decide that — coherence, stability under resampling,
sensitivity to `k`, topic composition, and a blinded word-intrusion task for a
human to complete. Read `evaluation.json` before either model's own output.

The intrusion task comes back as two files, and the split is the point.
`intrusion_task.csv` is what you fill in: an opaque item id, six words, and a
blank `intruder_guess` for the word that does not belong. `intrusion_key.csv`
holds the answers — **do not open it first**, and do not open `nmf.json` either,
because it publishes the topic word lists the task is drawn from. Items from
both models are shuffled together and their ids decode to nothing, so the file
cannot be answered except by reading the words. Leave a row blank to abstain;
an abstention is reported separately rather than counted wrong. Then, locally:

```bash
python scripts/score_intrusion.py
```

That writes `intrusion_score.json` beside the task and `notes/07_intrusion.md`,
with accuracy per model, its denominator, and the 1-in-6 chance rate to read it
against. Pass `--task` if the completed file lives outside the repository; it is
recorded by name and hash rather than by path, so a note never carries a home
directory off the cluster.

Its `calibration` block is worth reading first. NMF's abstention threshold is not
a setting: the job refits the baseline on the frozen sample dealt out at random
and takes the 95th percentile of the shares that produces, so "unassigned" means
"no more concentrated than noise" rather than "below a number somebody typed".
The block records the threshold, the floor 1/k it must beat, both share
distributions and the unassigned share across a range of thresholds. A run whose
`binds` is false found a baseline that concentrates no better on the Council than
on shuffled words, and its topics should be read as labels rather than findings.

## Speech-similarity map

Step 21 uses the full schema-2 vectors from step 06. Submit it in the same
isolated analysis workspace with a successful-job dependency:

```sh
sbatch --dependency=afterok:EMBED_JOB --kill-on-invalid-dep=yes scripts/cluster/submit_semantic.sh
```

Replace `EMBED_JOB` with the embedding job ID. This is CPU work and requests
one CPU for deterministic ANN/UMAP, 64 GB RAM and four hours. `UNSC_EMBEDDINGS`
selects the embedding directory (default `data/derived/embeddings`, matching
step 06). It refuses incomplete,
stale or non-unit vectors and ANN recall below 0.8. Outputs are archived and
include a compact map, 256 on-demand neighbour shards and file checksums.
Retrieve the complete directory into `data/derived/semantic/`, then run
`python scripts/export_web.py`; a partial directory fails rather than becoming
an apparently valid waiting state. A missing directory yields a waiting state.
GPU output is reviewed before publication. Package the contents of the validated
directory as a ZIP containing `manifest.json`, `map.json` and 256 neighbour files;
upload it as a GitHub release asset and update `config/semantic-release.json`
with the asset URL and archive, manifest and corpus SHA-256 hashes, plus
`corpus_content_sha256` from `lib.semantic_release.corpus_fingerprint`. This binds
exact speech bodies and map attributes independently of the Parquet writer.
The deployment
restores that pin with `python scripts/fetch_semantic.py` before rebuilding the
payload. Local builds can run the same command. Downloads and individual files
are verified before atomic installation; the exporter also checks the actual
corpus. Cache eviction therefore does not remove the published map.

The lemma launcher allocates spaCy worker processes to CPUs while explicitly
pinning each worker's numerical libraries to one thread. A private runtime
overlay may be supplied through `PYTHONPATH`; record its actual package versions
in the generated manifest rather than changing shared environments mid-run.

## Acknowledgement

festus is operated by the **Bayreuth Centre for High Performance Computing
(BZHPC)**, a central scientific institution of the University of Bayreuth, and
its hardware is DFG-funded. The centre calls the funding acknowledgement
mandatory, not a courtesy, and asks for this wording — quoted from the
[Festus system guide](https://www.hpc.uni-bayreuth.de/clusters/festus/) as it
read on 15 September 2026:

> Calculations were performed using the festus-cluster of the Bayreuth Centre
> for High Performance Computing (https://www.bzhpc.uni-bayreuth.de), funded by
> the Deutsche Forschungsgemeinschaft (DFG, German Research Foundation) -
> 523317330.

It applies whenever a published result depends on steps 06, 07, 10 or 14, which
is currently every result on the Usage page, the semantic map and the lemma
layer. It is carried in `README.md` and on the dashboard's Methods page, and it
belongs in the paper as well. `CITATION.cff` has no field for a funding
acknowledgement under CFF 1.2.0, so it is not recorded there. Re-check the
wording against the system guide before a publication rather than copying it
from here.
