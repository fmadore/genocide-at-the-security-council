"""What a step 14 run records: the instrument that answered, and what it wrote.

`runtime_record` is the instrument, one block per backend, bound into the
run's identity and into its reasoning probe. `RunRecord` is the run directory:
validated rows, refused speeches and the manifest's counters, which reach the
disk together or not at all (`lib.run_store`).
"""

from __future__ import annotations

import argparse
import os
import re
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import annotate, artifacts, console, llm, model_runs, prompts, run_store
from .annotate import Outcome, Speech
from .annotation_transport import (
    EMPTY_USAGE,
    MAX_OUTPUT_TOKENS,
    MISTRAL_EFFORTS,
    ResponseTruncated,
    output_text,
    usage_of,
)
from .paths import ROOT
from .text import sentence_spans


def run_files(directory: Path) -> dict[str, Path]:
    return {
        "manifest": directory / "manifest.json",
        "annotations": directory / "annotations.jsonl",
        "failures": directory / "failures.jsonl",
    }


def harvest(
    outcome: Outcome,
    scope: dict[str, Speech],
    meta: llm.RunMeta,
    referents: set[str],
    paths: dict[str, Path],
    already: frozenset[str] = frozenset(),
    *,
    staged: dict[str, list[dict]] | None = None,
    batch: str = "",
    constraints: frozenset[str] = frozenset(),
) -> dict[str, int]:
    """Validate, locate the evidence, and append. One bad speech loses one speech.

    `already` names speeches whose complete rows were on disk before this
    scheduler pass began. It guards a resumed run against duplicating durable
    rows. `usage_refusals.row_problems` would refuse duplicates rather than
    repair them, which is the right refusal about a fault that should not have
    happened.
    """
    rows: list[dict[str, object]] = []
    failures = list(outcome.failures)
    invalid = relocated = truncations = 0
    totals = dict(EMPTY_USAGE)

    for custom_id, body in outcome.responses.items():
        speech = scope.get(custom_id)
        if speech is None:
            failures.append(
                {
                    "custom_id": custom_id,
                    "kind": "validation_failure",
                    "reason": "not a speech in this run",
                }
            )
            continue
        if speech.filename in already:
            continue
        for key, value in usage_of(body).items():
            totals[key] += value
        try:
            labels = llm.validate_response(
                output_text(body),
                ordinals=[item.ordinal for item in speech.occurrences],
                referents=referents,
                sentences=(
                    len(sentence_spans(speech.body))
                    if prompts.SENTENCE_EVIDENCE in constraints
                    else 0
                ),
            )
            annotated = llm.annotation_rows(speech.occurrences, speech.body, labels, meta)
            for row in annotated:
                llm.validate_row(row, referents)
        except ResponseTruncated as error:
            truncations += 1
            failures.append(
                {"custom_id": custom_id, "kind": "truncation", "reason": f"truncated: {error}"}
            )
            continue
        except (ValueError, KeyError) as error:
            failures.append(
                {
                    "custom_id": custom_id,
                    "kind": "validation_failure",
                    "reason": f"{type(error).__name__}: {error}",
                }
            )
            continue
        invalid += sum(1 for row in annotated if not row["evidence_valid"])
        relocated += sum(1 for row in annotated if row["evidence_relocated"])
        rows.extend(annotated)

    failure_rows = [
        {
            **failure,
            **({"batch": batch} if batch else {}),
            "run_id": meta.run_id,
            "recorded_at": meta.annotated_at,
        }
        for failure in failures
    ]
    written = len(rows)
    if staged is not None:
        staged.update({"annotations.jsonl": rows, "failures.jsonl": failure_rows})
    else:
        if rows:
            model_runs.append_rows(paths["annotations"], rows)
        if failure_rows:
            model_runs.append_rows(paths["failures"], failure_rows)
    return {
        "written": written,
        "failures": len(failures),
        "evidence_invalid": invalid,
        "evidence_relocated": relocated,
        "truncations": truncations,
        **totals,
    }


def runtime_record(args: argparse.Namespace) -> dict[str, object]:
    """The self-hosted or hosted API facts required to reproduce a new run."""
    if os.environ.get("OLLAMA_BASE_URL") and not os.environ.get("VLLM_BASE_URL"):
        return _ollama_runtime_record(args)
    if os.environ.get("MISTRAL_BASE_URL") and not os.environ.get("VLLM_BASE_URL"):
        return _mistral_runtime_record(args)
    required = {
        "model_revision": "VLLM_MODEL_REVISION",
        "vllm_version": "VLLM_VERSION",
        "gpu_model": "VLLM_GPU_MODEL",
        "gpu_count": "VLLM_GPU_COUNT",
        "max_model_len": "VLLM_MAX_MODEL_LEN",
        "max_num_seqs": "VLLM_MAX_NUM_SEQS",
        "reasoning_parser": "VLLM_REASONING_PARSER",
        "quantization": "VLLM_QUANTIZATION",
        "tensor_parallel_size": "VLLM_TENSOR_PARALLEL_SIZE",
    }
    absent = [variable for variable in required.values() if not os.environ.get(variable)]
    if absent:
        console.fail(
            "The vLLM runtime record is incomplete",
            [f"missing {', '.join(absent)}", "use scripts/cluster/submit_annotate.sh"],
        )
    values = {key: os.environ[variable] for key, variable in required.items()}
    revision = values["model_revision"]
    if len(revision) != 40 or any(character not in "0123456789abcdefABCDEF" for character in revision):
        console.fail("VLLM_MODEL_REVISION must be a full 40-character commit SHA")
    return {
        "route": "openai-compatible-responses",
        "served_model": args.model,
        "model_revision": revision,
        "quantization": values["quantization"],
        "vllm_version": values["vllm_version"],
        "environments": {
            "annotator": "locked+llm-client-overlay",
            "server": "vllm",
        },
        "hardware": {
            "gpu_model": values["gpu_model"],
            "gpu_count": int(values["gpu_count"]),
        },
        "serving": {
            "max_model_len": int(values["max_model_len"]),
            "max_num_seqs": int(values["max_num_seqs"]),
            "reasoning_parser": values["reasoning_parser"],
            "tensor_parallel_size": int(values["tensor_parallel_size"]),
            "prefix_caching": True,
            "speculative_decoding": None,
            "moe_backend": os.environ.get("VLLM_MOE_BACKEND") or None,
            # Absent from runs made before the qwen4 profile, which served neither.
            "trust_remote_code": os.environ.get("VLLM_TRUST_REMOTE_CODE") == "1",
            "language_model_only": os.environ.get("VLLM_LANGUAGE_MODEL_ONLY") == "1",
        },
        "reasoning": {
            "parameter": "enable_thinking" if args.reasoning_location == "enable_thinking" else "reasoning_effort",
            "value": args.reasoning_effort == "high" if args.reasoning_location == "enable_thinking" else args.reasoning_effort,
            "location": "chat_template_kwargs" if args.reasoning_location == "enable_thinking" else args.reasoning_location,
        },
        "sampling": {"temperature": args.temperature, "top_p": args.top_p},
        "max_output_tokens": MAX_OUTPUT_TOKENS,
    }


def _mistral_runtime_record(args: argparse.Namespace) -> dict[str, object]:
    """The Mistral API instrument facts recorded in the probe and run manifest."""
    if args.reasoning_effort not in MISTRAL_EFFORTS:
        console.fail(
            f"Mistral 5 supports reasoning_effort in {', '.join(MISTRAL_EFFORTS)}, "
            f"not {args.reasoning_effort!r}"
        )
    if float(args.temperature) != 1.0:
        console.fail(
            "Mistral 5 controls temperature via reasoning_effort; pass --temperature 1.0"
        )
    api_base = re.sub(r"/v1/?$", "", os.environ["MISTRAL_BASE_URL"].rstrip("/"))
    return {
        "route": "mistral-chat-completions",
        "served_model": args.model,
        "api_base": api_base,
        "environments": {
            "annotator": "locked",
            "server": "mistral-api",
        },
        "reasoning": {
            "parameter": "reasoning_effort",
            "value": args.reasoning_effort,
            "location": "request",
        },
        "sampling": {"temperature": args.temperature, "top_p": args.top_p},
        "max_output_tokens": MAX_OUTPUT_TOKENS,
    }


def _ollama_runtime_record(args: argparse.Namespace) -> dict[str, object]:
    """The Ollama server and weight digest facts required to reproduce a Mac/local run."""
    required = {
        "model_digest": "OLLAMA_MODEL_DIGEST",
        "ollama_version": "OLLAMA_VERSION",
        "runner": "OLLAMA_RUNNER",
        "quantization": "OLLAMA_QUANTIZATION",
        "context_length": "OLLAMA_CONTEXT_LENGTH",
    }
    absent = [variable for variable in required.values() if not os.environ.get(variable)]
    if absent:
        console.fail(
            "The Ollama runtime record is incomplete",
            [f"missing {', '.join(absent)}", "use scripts/run_mac_annotate.py"],
        )
    values = {key: os.environ[variable] for key, variable in required.items()}
    digest = values["model_digest"].removeprefix("sha256:")
    if len(digest) != 64 or any(character not in "0123456789abcdefABCDEF" for character in digest):
        console.fail("OLLAMA_MODEL_DIGEST must be a full 64-character SHA-256 hex digest")
    return {
        "route": "ollama-responses",
        "served_model": args.model,
        "model_digest": digest.lower(),
        "quantization": values["quantization"],
        "ollama_version": values["ollama_version"],
        "runner": values["runner"],
        "environments": {
            "annotator": "locked",
            "server": "ollama",
        },
        "hardware": {
            "accelerator": os.environ.get("OLLAMA_HARDWARE") or "unspecified",
        },
        "serving": {
            "context_length": int(values["context_length"]),
            "prefix_caching": True,
        },
        "reasoning": {
            "parameter": "enable_thinking" if args.reasoning_location == "enable_thinking" else "reasoning_effort",
            "value": args.reasoning_effort == "high" if args.reasoning_location == "enable_thinking" else args.reasoning_effort,
            "location": "chat_template_kwargs" if args.reasoning_location == "enable_thinking" else args.reasoning_location,
        },
        "sampling": {"temperature": args.temperature, "top_p": args.top_p},
        "max_output_tokens": MAX_OUTPUT_TOKENS,
    }


def served_names(result: Outcome) -> Counter[str]:
    """How many answers came back under each model name the server gave."""
    return Counter(str(body.get("model") or "unreported") for body in result.responses.values())


class RunRecord:
    """What a run has on disk, and the one way a pass adds to it.

    Holds the artefact counts, established once from the files and then updated
    from each response. Re-reading the full JSONL after every speech would turn
    a linear run into a quadratic one; relying on memory alone would lose the
    checkpoint on a walltime kill. Rows, failures and the atomic manifest are
    therefore all flushed by `checkpoint` before the next answer is consumed.
    """

    def __init__(
        self,
        directory: Path,
        speeches: Sequence[Speech],
        *,
        meta: llm.RunMeta,
        previous: dict[str, Any],
        already: frozenset[str],
        referents: set[str],
        referents_sha256: str,
        constraints: frozenset[str],
        runtime: dict[str, object],
        identity_sha256: str,
        probe_sha256: str,
        mode: str,
        limit: int | None,
    ) -> None:
        self.directory = directory
        self.paths = run_files(directory)
        self.manifest: dict[str, Any] = previous
        self.meta = meta
        self.mode = mode
        self.limit = limit
        self.speeches = speeches
        self.scope = {speech.custom_id: speech for speech in speeches}
        self.planned_occurrences = sum(len(speech.occurrences) for speech in speeches)
        self.already = already
        self.referents = referents
        self.referents_sha256 = referents_sha256
        self.constraints = constraints
        self.runtime = runtime
        self.identity_sha256 = identity_sha256
        self.probe_sha256 = probe_sha256
        self.source_commit = artifacts.git_commit(ROOT)
        self.pass_id = (
            f"{os.environ.get('SLURM_JOB_ID', 'local')}-"
            f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}-{os.getpid()}"
        )

        rows = model_runs.read_rows(self.paths["annotations"])
        refused = {
            str(row.get("custom_id", "")) for row in model_runs.read_rows(self.paths["failures"])
        }
        # Every custom_id this run has already had an answer for: the speeches
        # whose rows are on disk, and the speeches whose answers were refused.
        # Counting either again is how a manifest comes to report more answers
        # than it ever sent requests.
        self.answered = {
            speech.custom_id for speech in speeches if speech.filename in already
        } | refused
        per_speech: dict[str, int] = {}
        for row in rows:
            name = str(row.get("filename", ""))
            per_speech[name] = per_speech.get(name, 0) + 1
        self.covered = {
            speech.filename
            for speech in speeches
            if per_speech.get(speech.filename, 0) >= len(speech.occurrences)
        }
        self.outstanding = refused & {
            speech.custom_id for speech in speeches if speech.filename not in self.covered
        }
        self.written = len(rows)
        self.evidence_invalid = sum(1 for row in rows if not row.get("evidence_valid"))
        self.evidence_relocated = sum(1 for row in rows if row.get("evidence_relocated"))
        self.appended = self.failed = 0
        #: Changed by `lib.annotation_jobs`, and saved by the next checkpoint.
        self.jobs = annotate.recorded_jobs(previous)

    def settled(self, batch: str) -> set[str]:
        """The custom_ids whose answer in one job has already been dealt with.

        A speech with its rows on disk needs nothing from any job. A refused
        answer settles only the job it came from: the speech may have been
        asked again in a later one.
        """
        covered = {speech.custom_id for speech in self.speeches if speech.filename in self.covered}
        return covered | {
            str(row.get("custom_id", ""))
            for row in model_runs.read_rows(self.paths["failures"])
            if row.get("batch") == batch
        }

    def checkpoint(self, result: Outcome, *, batch: str = "") -> None:
        """Validate what came back, then commit its rows and the manifest as one.

        `batch` is the hosted job the answers came from, recorded with each one
        that is refused.
        """
        staged: dict[str, list[dict]] = {}
        tally = harvest(
            result, self.scope, self.meta, self.referents, self.paths, already=self.already,
            staged=staged, constraints=self.constraints, batch=batch,
        )
        self.appended += tally["written"]
        self.failed += tally["failures"]
        self.written += tally["written"]
        self.evidence_invalid += tally["evidence_invalid"]
        self.evidence_relocated += tally["evidence_relocated"]

        result_ids = {*result.responses, *(str(row.get("custom_id", "")) for row in result.failures)}
        successful: set[str] = set()
        if tally["written"]:
            for custom_id in result.responses:
                speech = self.scope.get(custom_id)
                if speech is not None and tally["written"] == len(speech.occurrences):
                    self.covered.add(speech.filename)
                    successful.add(custom_id)
        for custom_id in result.responses:
            speech = self.scope.get(custom_id)
            if speech is not None and speech.filename in self.covered:
                successful.add(custom_id)
        self.outstanding.difference_update(successful)
        self.outstanding.update(result_ids - successful)

        self.manifest = annotate.write_manifest(
            self.paths["manifest"],
            self.manifest,
            meta=self.meta,
            referents_sha256=self.referents_sha256,
            mode=self.mode,
            limit=self.limit,
            batch_ids=[str(job["id"]) for job in self.jobs if job["id"]],
            planned_requests=len(self.speeches),
            planned_occurrences=self.planned_occurrences,
            requests=result.requests,
            returned=annotate.fresh_returns(result.responses, self.answered),
            complete=len(self.covered),
            written=self.written,
            parse_failures=len(self.outstanding),
            evidence_invalid=self.evidence_invalid,
            evidence_relocated=self.evidence_relocated,
            usage={key: tally[key] for key in EMPTY_USAGE},
            runtime=self.runtime,
            truncations=tally["truncations"],
            pass_id=self.pass_id,
            source_commit=self.source_commit,
            persist=False,
            batch_jobs=self.jobs,
            answered_by=served_names(result) if self.mode.startswith("mistral") else None,
        )
        self.answered.update(result.responses)
        self.manifest["identity_sha256"] = self.identity_sha256
        self.manifest["probe_sha256"] = self.probe_sha256
        run_store.commit(self.directory, staged, self.manifest)
