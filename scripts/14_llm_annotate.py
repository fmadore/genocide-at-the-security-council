"""Annotate every `genocide` occurrence through a local vLLM server.

**This step is never run by CI and never run by the deploy.** It is the only
thing in the repository that writes model interpretations, and the GitHub Pages
build never runs it. What it produces is therefore a *committed input* —
`model_annotations/genocide/runs/<run_id>/` — read by `15_usage.py` exactly as
the human annotations under `annotations/` are read by 03. See
`model_annotations/README.md`, and docs/PLAN.md §5: no model output may
overwrite corpus text, lexicon counts or human annotations. Nothing here writes
into `annotations/`, into any parquet, or into any lexicon artefact.

The OpenAI-compatible base URL is read from `VLLM_BASE_URL` in the environment,
never from an argument. The server normally binds to loopback on the compute
node, so the annotation job needs no API key and exposes no port. The model id
is still an explicit argument because it identifies the analytical instrument.

A speech whose response fails validation contributes no rows. It is recorded in
`failures.jsonl` with the reason and left absent, because the alternative — a
repaired or retried-until-plausible annotation — is an annotation nobody wrote.
15 reports the resulting coverage gap.

Usage:
    export VLLM_BASE_URL=http://127.0.0.1:8000/v1
    python scripts/14_llm_annotate.py --run-id 2026-09-05-qwen-pilot \\
        --model Qwen/Qwen3.8-27B --reasoning-effort xhigh --limit 25
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import annotate, artifacts, audit, console, llm, model_runs, prompts, run_store
from lib.annotate import Builder, Outcome, Speech
from lib.paths import INTERIM, ROOT, ensure_dirs, rel
from lib.text import sentence_spans

#: The population, columns, ceiling and manifest live in `lib.annotate`, where
#: transport-independent run rules cannot drift from this entry point; the
#: store's files are named in `lib.model_runs`.
TERM = annotate.TERM
COLUMNS = annotate.COLUMNS

STORE = model_runs.STORE
PROMPT = model_runs.PROMPT
RUNS = model_runs.RUNS
SMOKE_RUNS = model_runs.SMOKE_RUNS
PUBLISHED_RUNS = model_runs.PUBLISHED_RUNS
REFERENTS = model_runs.REFERENTS

#: Raw API bodies, for debugging one run rather than for citing it. Under
#: `data/interim/`, which `.gitignore` excludes: they are large, and they carry
#: nothing the validated rows do not.
RAW = INTERIM / "llm_raw"

#: The server is launched with a 65,536-token context. The output bound remains
#: generous but cannot claim more room than that shared window provides.
MAX_OUTPUT_TOKENS = 65_536

EMPTY_USAGE = {
    "input_tokens": 0,
    "output_tokens": 0,
    "reasoning_tokens": 0,
    "cached_tokens": 0,
}


class ResponseTruncated(ValueError):
    """The server reached the output cap before an answer existed."""




# --- The API, kept behind functions so the import stays lazy -----------------


class _JsonResponse:
    """Thin wrapper matching the OpenAI SDK's `.model_dump(mode="json")` contract."""

    def __init__(self, payload: dict[str, object]) -> None:
        self._payload = payload

    def model_dump(self, *, mode: str = "json") -> dict[str, object]:
        return self._payload


class _OllamaResponses:
    def __init__(self, base_url: str, timeout: float) -> None:
        self._url = base_url.rstrip("/") + "/responses"
        self._timeout = timeout

    def create(self, **kwargs: object) -> _JsonResponse:
        body = dict(kwargs)
        extra = body.pop("extra_body", None)
        if isinstance(extra, dict):
            body.update(extra)
        # Ollama's /v1/responses reads `reasoning.effort` rather than vLLM's
        # `chat_template_kwargs`. Translate boolean thinking (`enable_thinking`,
        # used by Gemma 4) and `reasoning_effort` so both profiles work identically.
        ctk = body.pop("chat_template_kwargs", None)
        if isinstance(ctk, dict) and "reasoning" not in body:
            if "enable_thinking" in ctk:
                body["reasoning"] = {"effort": "high" if ctk["enable_thinking"] else "none"}
            elif "reasoning_effort" in ctk:
                body["reasoning"] = {"effort": ctk["reasoning_effort"]}
        data = json.dumps(body).encode("utf-8")
        req = urllib.request.Request(
            self._url,
            data=data,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as response:
                return _JsonResponse(json.load(response))
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")[:400]
            raise RuntimeError(f"HTTP {error.code} from {self._url}: {detail}") from error


class _OllamaClient:
    """Stdlib HTTP client for Ollama's `/v1/responses` endpoint (needs no `openai` SDK)."""

    def __init__(self, base_url: str, timeout: float = 3600.0) -> None:
        self.responses = _OllamaResponses(base_url, timeout)


MISTRAL_EFFORTS = ("low", "high", "max")


def mistral_chat_body(responses_body: dict[str, object]) -> dict[str, object]:
    """Translate the repo's Responses API body into Mistral `/v1/chat/completions`.

    Mistral 5 accepts `reasoning_effort` in (`low`, `high`, `max`) and rejects any
    `temperature` other than `1.0` (temperature is controlled by `reasoning_effort`).
    """
    messages: list[dict[str, object]] = []
    for item in responses_body.get("input") or []:
        if not isinstance(item, dict):
            continue
        role = "system" if item.get("role") == "developer" else str(item.get("role", "user"))
        messages.append({"role": role, "content": item.get("content", "")})

    body: dict[str, object] = {
        "model": str(responses_body["model"]),
        "messages": messages,
    }
    if "max_output_tokens" in responses_body:
        body["max_tokens"] = responses_body["max_output_tokens"]
    reasoning = responses_body.get("reasoning")
    if isinstance(reasoning, dict) and reasoning.get("effort"):
        effort = str(reasoning["effort"])
        if effort not in MISTRAL_EFFORTS:
            raise ValueError(
                f"Mistral 5 supports reasoning_effort in {', '.join(MISTRAL_EFFORTS)}, not {effort!r}"
            )
        body["reasoning_effort"] = effort
    text_cfg = responses_body.get("text")
    if isinstance(text_cfg, dict) and isinstance(text_cfg.get("format"), dict):
        fmt = text_cfg["format"]
        if fmt.get("type") == "json_schema":
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {
                    "name": fmt.get("name", llm.SCHEMA_NAME),
                    "strict": bool(fmt.get("strict", True)),
                    "schema": fmt["schema"],
                },
            }
    top_p = responses_body.get("top_p")
    if top_p is not None and float(top_p) != 1.0:
        body["top_p"] = float(top_p)
    return body


def mistral_to_responses(chat_body: dict[str, object]) -> dict[str, object]:
    """Convert a Mistral `/v1/chat/completions` JSON response into Responses API shape."""
    choices = chat_body.get("choices") or []
    choice = choices[0] if isinstance(choices, list) and choices else {}
    finish = str(choice.get("finish_reason") or "")
    msg = choice.get("message") if isinstance(choice, dict) else {}
    content = msg.get("content") if isinstance(msg, dict) else ""

    reasoning_parts: list[str] = []
    text_parts: list[str] = []
    if isinstance(content, str):
        text_parts.append(content)
    elif isinstance(content, list):
        for chunk in content:
            if not isinstance(chunk, dict):
                continue
            ctype = chunk.get("type")
            if ctype == "text" and isinstance(chunk.get("text"), str):
                text_parts.append(chunk["text"])
            elif ctype == "thinking":
                inner = chunk.get("thinking")
                if isinstance(inner, str):
                    reasoning_parts.append(inner)
                elif isinstance(inner, list):
                    for part in inner:
                        if isinstance(part, dict) and isinstance(part.get("text"), str):
                            reasoning_parts.append(part["text"])

    output: list[dict[str, object]] = []
    if reasoning_parts:
        output.append(
            {
                "type": "reasoning",
                "summary": [{"type": "summary_text", "text": "".join(reasoning_parts)}],
            }
        )
    if text_parts:
        output.append(
            {
                "type": "message",
                "role": "assistant",
                "content": [{"type": "output_text", "text": "".join(text_parts)}],
            }
        )

    raw_usage = chat_body.get("usage") if isinstance(chat_body.get("usage"), dict) else {}
    p_det = raw_usage.get("prompt_tokens_details") or {}
    c_det = raw_usage.get("completion_tokens_details") or {}
    usage = {
        "input_tokens": int(raw_usage.get("prompt_tokens") or 0),
        "output_tokens": int(raw_usage.get("completion_tokens") or 0),
        "input_tokens_details": {
            "cached_tokens": int(p_det.get("cached_tokens") or 0) if isinstance(p_det, dict) else 0
        },
        "output_tokens_details": {
            "reasoning_tokens": (
                int(c_det.get("reasoning_tokens") or 0) if isinstance(c_det, dict) else 0
            )
        },
    }
    result: dict[str, object] = {
        "id": chat_body.get("id"),
        "model": chat_body.get("model"),
        "status": "incomplete" if finish == "length" else "completed",
        "output": output,
        "usage": usage,
    }
    if finish == "length":
        result["incomplete_details"] = {"reason": "max_output_tokens"}
    return result


class _MistralResponses:
    def __init__(self, base_url: str, api_key: str, timeout: float) -> None:
        self._root = re.sub(r"/v1/?$", "", base_url.rstrip("/"))
        self._api_key = api_key
        self._timeout = timeout

    def _headers(self, content_type: str | None = "application/json") -> dict[str, str]:
        h = {"Authorization": f"Bearer {self._api_key}"}
        if content_type:
            h["Content-Type"] = content_type
        return h

    def create(self, **kwargs: object) -> _JsonResponse:
        body = dict(kwargs)
        extra = body.pop("extra_body", None)
        if isinstance(extra, dict):
            body.update(extra)
        chat_payload = mistral_chat_body(body)
        url = f"{self._root}/v1/chat/completions"
        req = urllib.request.Request(
            url,
            data=json.dumps(chat_payload).encode("utf-8"),
            headers=self._headers(),
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as response:
                return _JsonResponse(mistral_to_responses(json.load(response)))
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")[:400]
            raise RuntimeError(f"HTTP {error.code} from {url}: {detail}") from error

    def upload_batch_file(self, lines: Sequence[dict[str, object]]) -> str:
        """Upload a JSONL batch file to `/v1/files` (`purpose=batch`) via stdlib multipart."""
        boundary = f"----unscbatch{uuid.uuid4().hex}"
        jsonl = ("\n".join(json.dumps(line, ensure_ascii=False) for line in lines) + "\n").encode(
            "utf-8"
        )
        parts = [
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"purpose\"\r\n\r\nbatch\r\n".encode(),
            (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="file"; filename="requests.jsonl"\r\n'
                "Content-Type: application/jsonl\r\n\r\n"
            ).encode()
            + jsonl
            + b"\r\n",
            f"--{boundary}--\r\n".encode(),
        ]
        url = f"{self._root}/v1/files"
        req = urllib.request.Request(
            url,
            data=b"".join(parts),
            headers=self._headers(f"multipart/form-data; boundary={boundary}"),
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as response:
                return str(json.load(response)["id"])
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")[:400]
            raise RuntimeError(f"HTTP {error.code} from {url}: {detail}") from error

    def create_batch_job(
        self, file_id: str, *, model: str, metadata: dict[str, str] | None = None
    ) -> dict[str, object]:
        payload: dict[str, object] = {
            "input_files": [file_id],
            "model": model,
            "endpoint": "/v1/chat/completions",
        }
        if metadata:
            payload["metadata"] = metadata
        url = f"{self._root}/v1/batch/jobs"
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=self._headers(),
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")[:400]
            raise RuntimeError(f"HTTP {error.code} from {url}: {detail}") from error

    def get_batch_job(self, job_id: str) -> dict[str, object]:
        url = f"{self._root}/v1/batch/jobs/{job_id}"
        req = urllib.request.Request(url, headers=self._headers(None), method="GET")
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")[:400]
            raise RuntimeError(f"HTTP {error.code} from {url}: {detail}") from error

    def download_file_jsonl(self, file_id: str) -> list[dict[str, object]]:
        url = f"{self._root}/v1/files/{file_id}/content"
        req = urllib.request.Request(url, headers=self._headers(None), method="GET")
        try:
            with urllib.request.urlopen(req, timeout=self._timeout) as response:
                text = response.read().decode("utf-8")
        except urllib.error.HTTPError as error:
            detail = error.read().decode("utf-8", errors="replace")[:400]
            raise RuntimeError(f"HTTP {error.code} from {url}: {detail}") from error
        return [json.loads(line) for line in text.splitlines() if line.strip()]


class _MistralClient:
    """Stdlib HTTP client for Mistral `/v1/chat/completions` and Batch APIs."""

    def __init__(self, base_url: str, api_key: str, timeout: float = 3600.0) -> None:
        self.responses = _MistralResponses(base_url, api_key, timeout)


def backend_name() -> str:
    """Return `'vllm'`, `'ollama'`, or `'mistral'` from the environment; refuse ambiguity."""
    active = [
        name
        for name, var in (
            ("vllm", "VLLM_BASE_URL"),
            ("ollama", "OLLAMA_BASE_URL"),
            ("mistral", "MISTRAL_BASE_URL"),
        )
        if os.environ.get(var)
    ]
    if len(active) > 1:
        console.fail(
            f"Multiple annotation backends are set ({', '.join(active)})",
            ["unset all but one of VLLM_BASE_URL, OLLAMA_BASE_URL, MISTRAL_BASE_URL"],
        )
    if active:
        return active[0]
    console.fail(
        "VLLM_BASE_URL is not set (and neither OLLAMA_BASE_URL nor MISTRAL_BASE_URL is set)",
        [
            "start vLLM (scripts/cluster/submit_annotate.sh), Ollama (scripts/run_mac_annotate.py), "
            "or Mistral (scripts/run_mistral_annotate.py)",
            "export its base URL in the environment; never put the route on the command line",
        ],
    )
    raise AssertionError("unreachable")  # pragma: no cover


def client(timeout: float = 3600.0):
    """A protocol client for the vLLM, Ollama, or Mistral endpoint.

    For vLLM, imported lazily so the deterministic pipeline and CI do not install
    the optional SDK. For Ollama and Mistral, uses the standard library so the
    byte-locked environment needs no overlay at all.
    """
    backend = backend_name()
    if backend == "ollama":
        return _OllamaClient(os.environ["OLLAMA_BASE_URL"], timeout=timeout)
    if backend == "mistral":
        api_key = os.environ.get("MISTRAL_API_KEY", "").strip()
        if not api_key:
            console.fail("MISTRAL_API_KEY is not set", ["set MISTRAL_API_KEY in .env or environment"])
        return _MistralClient(os.environ["MISTRAL_BASE_URL"], api_key, timeout=timeout)
    from openai import OpenAI

    return OpenAI(base_url=os.environ["VLLM_BASE_URL"], api_key="not-used", timeout=timeout)


def output_text(body: dict[str, object]) -> str:
    """The single text output of one Responses API result.

    Refusals and truncation are raised as parse failures rather than smoothed
    over: both mean this speech has no annotation, and saying which one it was
    is the difference between a fixable run and a mysterious one.
    """
    status = str(body.get("status", ""))
    if status == "incomplete":
        details = body.get("incomplete_details")
        reason = details.get("reason", "unknown") if isinstance(details, dict) else "unknown"
        if reason in {"max_output_tokens", "max_tokens"}:
            raise ResponseTruncated(f"response incomplete ({reason})")
        raise ValueError(f"response incomplete ({reason})")
    chunks = []
    for item in body.get("output") or []:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        for content in item.get("content") or []:
            if not isinstance(content, dict):
                continue
            if content.get("type") == "refusal":
                raise ValueError(f"model refused: {content.get('refusal', '')}"[:300])
            if content.get("type") == "output_text":
                chunks.append(str(content.get("text", "")))
    if not chunks:
        raise ValueError(f"no text output (status {status or 'unknown'})")
    return "".join(chunks)


def reasoning_chars(body: dict[str, object]) -> int:
    """Characters emitted inside explicit `reasoning` output items, or zero.

    Measured directly from the response body, never estimated. Ollama's
    `/v1/responses` returns the reasoning trace in `output[].summary[].text`
    while currently reporting `output_tokens_details.reasoning_tokens: 0`; the
    reasoning probe records this beside `reasoning_tokens` so it can still
    verify that a ladder climbs without fabricating a token count.
    """
    total = 0
    for item in body.get("output") or []:
        if not isinstance(item, dict) or item.get("type") != "reasoning":
            continue
        for entry in item.get("summary") or []:
            if isinstance(entry, dict) and isinstance(entry.get("text"), str):
                total += len(entry["text"])
    return total


def usage_of(body: dict[str, object]) -> dict[str, int]:
    """Reported tokens, or zeros. Never estimated."""
    usage = body.get("usage")
    if not isinstance(usage, dict):
        return dict(EMPTY_USAGE)
    details = usage.get("output_tokens_details")
    reasoning = details.get("reasoning_tokens", 0) if isinstance(details, dict) else 0
    # `cached_tokens` is the share of the input served from the prompt cache and
    # billed at the cached rate. Reported, never inferred: it is the only number
    # that says whether the fixed prefix was actually cached, and a run without
    # it can only guess at what caching saved.
    inputs = usage.get("input_tokens_details")
    cached = inputs.get("cached_tokens", 0) if isinstance(inputs, dict) else 0
    return {
        "input_tokens": int(usage.get("input_tokens") or 0),
        "output_tokens": int(usage.get("output_tokens") or 0),
        "reasoning_tokens": int(reasoning or 0),
        "cached_tokens": int(cached or 0),
    }


# --- OpenAI-compatible transport --------------------------------------------


def live(
    api: object,
    speeches: Sequence[Speech],
    build: Builder,
    *,
    model: str,
    effort: str,
    reasoning_location: str,
    temperature: float,
    top_p: float,
    workers: int,
    raw: Path,
    cache_key: str = "",
    on_result: Callable[[Outcome], None] | None = None,
) -> Outcome:
    """Direct Responses API calls, durably yielded one response at a time."""
    outcome = Outcome()

    def ask(speech: Speech) -> tuple[str, dict[str, object] | None, str]:
        body = llm.request_body(
            build(speech),
            model=model,
            reasoning_effort=effort,
            max_output_tokens=annotate.output_ceiling(speech, MAX_OUTPUT_TOKENS),
            prompt_cache_key=cache_key,
            reasoning_location=reasoning_location,
            temperature=temperature,
            top_p=top_p,
        )

        try:
            response = api.responses.create(**llm.sdk_request_kwargs(body))
        except Exception as error:  # recorded as a failure, not retried further
            return speech.custom_id, None, f"{type(error).__name__}: {error}"[:300]
        return speech.custom_id, response.model_dump(mode="json"), ""

    raw_file = raw / f"live-{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}-{os.getpid()}.jsonl"
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(ask, speech): speech.custom_id for speech in speeches}
        for done, future in enumerate(as_completed(futures), start=1):
            custom_id, body, error = future.result()
            result = Outcome(requests=1)
            if body is None:
                failure = {
                    "custom_id": custom_id,
                    "kind": "transport_refusal",
                    "reason": error,
                    "batch": "live",
                }
                result.failures.append(failure)
                outcome.failures.append(failure)
            else:
                result.responses[custom_id] = body
                outcome.responses[custom_id] = body
                model_runs.append_rows(
                    raw_file,
                    [{"custom_id": custom_id, "response": {"status_code": 200, "body": body}}],
                )
            outcome.requests += 1
            if on_result is not None:
                on_result(result)
            if done % 25 == 0 or done == len(speeches):
                console.info(f"{done:,}/{len(speeches):,} speeches answered")
    return outcome


# --- Turning responses into rows ---------------------------------------------


def harvest(
    outcome: Outcome,
    scope: dict[str, Speech],
    meta: llm.RunMeta,
    referents: set[str],
    paths: dict[str, Path],
    already: frozenset[str] = frozenset(),
    *,
    staged: dict[str, list[dict]] | None = None,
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
        {**failure, "run_id": meta.run_id, "recorded_at": meta.annotated_at}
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


# --- Orchestration -----------------------------------------------------------


def run(args: argparse.Namespace) -> None:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args.run_id):
        console.fail("run-id must be a single safe directory name")
    directory = (SMOKE_RUNS if args.smoke else RUNS) / args.run_id
    with run_store.writer(directory):
        _run(args)


def _run(args: argparse.Namespace) -> None:
    ensure_dirs()
    if args.concurrency < 1:
        console.fail("--concurrency must be at least 1")
    if args.limit is not None and args.limit < 1:
        console.fail("--limit must be at least 1")
    if args.temperature < 0 or not 0 < args.top_p <= 1:
        console.fail("sampling values are invalid", ["temperature must be >= 0 and top-p in (0, 1]"])
    if args.smoke and args.limit is None:
        console.fail("--smoke requires --limit", ["a smoke run must never cover the full corpus"])
    mode = backend_name()

    directory = (SMOKE_RUNS if args.smoke else RUNS) / args.run_id
    paths = {
        "manifest": directory / "manifest.json",
        "annotations": directory / "annotations.jsonl",
        "failures": directory / "failures.jsonl",
    }

    console.step("Reading the prompt and the controlled referents")
    pack = prompts.load_prompt(PROMPT)
    # Current identifiers only, on both paths: the table the model is shown and
    # the set its answers are checked against are the same list, so a retired
    # category cannot be chosen and cannot be accepted if it somehow is.
    referent_list = audit.read_referent_list(REFERENTS)
    referents = referent_list.current
    table = llm.render_referents(llm.read_referent_table(REFERENTS))
    referents_sha256 = artifacts.sha256(REFERENTS)
    console.info(f"prompt version {pack.version}, sha256 {pack.sha256[:12]}")
    console.info(
        f"referent list v{referent_list.version}: {len(referents)} offered, "
        f"sha256 {referents_sha256[:12]}"
    )

    runtime = runtime_record(args)
    probe_path = INTERIM / "model_annotation_probes" / args.run_id / "probe.json"
    probe = json.loads(probe_path.read_text(encoding="utf-8")) if probe_path.exists() else {}
    if not (
        probe.get("passed") and probe.get("identity_sha256")
        and probe.get("prompt_sha256") == pack.sha256
        and probe.get("referents_sha256") == referents_sha256
        and probe.get("runtime") == runtime
        and probe.get("schema_version") == llm.SCHEMA_VERSION
    ):
        console.fail("A matching passed reasoning probe is required; run submit_annotate.sh first")

    console.step("Enumerating the term")
    everything, speeches, lexicon_version = annotate.gather(args.limit)
    batch_plan = getattr(args, "batch_plan", None)
    batch_index = getattr(args, "batch_index", None)
    batch_identity = None
    if batch_plan is not None or batch_index is not None:
        from lib import annotation_batches
        if batch_plan is None or batch_index is None or args.limit is not None or args.smoke:
            console.fail("Use --batch-plan and --batch-index together, without --limit or --smoke")
        document = json.loads(Path(batch_plan).read_text(encoding="utf-8"))
        speeches = annotation_batches.select(document, everything, batch_index)
        batch_identity = {"plan_sha256": run_store.digest(document), "index": batch_index}
    scope = {speech.custom_id: speech for speech in speeches}
    planned_occurrences = sum(len(speech.occurrences) for speech in speeches)
    enumerated = [item for speech in everything for item in speech.occurrences]
    probe_requests = [
        llm.request_body(
            llm.build_request(speech.meta, speech.body, speech.occurrences, pack, table, referent_ids=sorted(referents)),
            model=args.model, reasoning_effort=level,
            reasoning_location=args.reasoning_location,
            max_output_tokens=annotate.output_ceiling(speech, MAX_OUTPUT_TOKENS),
            temperature=args.temperature, top_p=args.top_p,
        )
        for level in probe.get("levels_requested", [])
        # The probe's whole pool, spares included, as its identity binds it.
        for speech in everything[:int(probe.get("candidates", probe.get("speeches_per_level", 0)))]
    ]
    if not probe_requests or run_store.digest(probe_requests) != probe.get("requests_sha256"):
        console.fail("Probe speech inputs changed; run the reasoning probe again")
    identity = {
        "run_id": args.run_id,
        "prompt_sha256": pack.sha256,
        "referents_sha256": referents_sha256,
        "schema_version": llm.SCHEMA_VERSION,
        "lexicon_version": lexicon_version,
        # A top-up plan asks about part of the corpus, and its batches are
        # merged over the population it planned; any other run, the corpus's.
        "population": (
            document["population"] if batch_identity is not None and "top_up" in document
            else sorted(item.occurrence_id for item in enumerated)
        ),
        "selected_speeches": sorted(scope),
        "requests_sha256": run_store.digest([
            llm.request_body(
                llm.build_request(speech.meta, speech.body, speech.occurrences, pack, table, referent_ids=sorted(referents)),
                model=args.model, reasoning_effort=args.reasoning_effort,
                reasoning_location=args.reasoning_location,
                max_output_tokens=annotate.output_ceiling(speech, MAX_OUTPUT_TOKENS),
                temperature=args.temperature, top_p=args.top_p,
            ) for speech in speeches
        ]),
        "runtime": runtime,
        "probe_sha256": artifacts.sha256(probe_path),
    }
    if batch_identity is not None:
        identity["batch"] = batch_identity
    identity_digest = run_store.bind_identity(directory, identity)
    run_store.recover(directory)
    previous = annotate.read_manifest(paths["manifest"])
    annotate.refuse_mismatch(previous, args.run_id, args.model, pack.sha256)

    meta = llm.RunMeta(
        run_id=args.run_id,
        model=args.model,
        prompt_version=pack.version,
        prompt_sha256=pack.sha256,
        reasoning_effort=args.reasoning_effort,
        lexicon_version=str(lexicon_version),
        referents_version=str(referent_list.version),
        term=TERM,
        annotated_at=datetime.now(UTC).date().isoformat(),
    )

    console.step("Choosing what still has to be asked")
    already = model_runs.completed(
        paths["annotations"], enumerated, prompt_sha256=pack.sha256, model=args.model
    )
    remaining = [speech for speech in speeches if speech.filename not in already]
    refused = {str(row.get("custom_id", "")) for row in model_runs.read_rows(paths["failures"])}
    if args.retry_failures:
        remaining = [speech for speech in remaining if speech.custom_id in refused]
        console.info(f"--retry-failures: {len(remaining):,} previously refused speeches")
    console.info(f"{len(already):,} speeches already annotated, {len(remaining):,} to go")

    # Every custom_id this run has already had an answer for: the speeches whose
    # rows are on disk, and the speeches whose answers were refused. A --poll
    # re-downloads both, and counting either again is how a manifest comes to
    # report more answers than it ever sent requests.
    answered = frozenset(
        {speech.custom_id for speech in speeches if speech.filename in already} | refused
    )

    raw = RAW / args.run_id
    raw.mkdir(parents=True, exist_ok=True)

    def build(speech: Speech) -> llm.SpeechRequest:
        return llm.build_request(
            speech.meta, speech.body, speech.occurrences, pack, table, referent_ids=sorted(referents)
        )

    # Establish the artefact counts once, then update them from each response.
    # Re-reading the full JSONL after every speech would turn a linear run into
    # a quadratic one; relying on memory alone would lose the checkpoint on a
    # walltime kill. Rows, failures and the atomic manifest are therefore all
    # flushed by `checkpoint` before the next completed future is consumed.
    rows = model_runs.read_rows(paths["annotations"])
    per_speech: dict[str, int] = {}
    for row in rows:
        name = str(row.get("filename", ""))
        per_speech[name] = per_speech.get(name, 0) + 1
    covered = {
        speech.filename
        for speech in speeches
        if per_speech.get(speech.filename, 0) >= len(speech.occurrences)
    }
    outstanding_ids = (
        {str(row.get("custom_id", "")) for row in model_runs.read_rows(paths["failures"])}
        & {speech.custom_id for speech in speeches if speech.filename not in covered}
    )
    written = len(rows)
    evidence_invalid = sum(1 for row in rows if not row.get("evidence_valid"))
    evidence_relocated = sum(1 for row in rows if row.get("evidence_relocated"))
    source_commit = artifacts.git_commit(ROOT)
    pass_id = (
        f"{os.environ.get('SLURM_JOB_ID', 'local')}-"
        f"{datetime.now(UTC).strftime('%Y%m%dT%H%M%SZ')}-{os.getpid()}"
    )
    manifest = previous
    total_appended = total_failures = 0

    def checkpoint(result: Outcome, *, batch_ids: Sequence[str] = ()) -> None:
        nonlocal manifest, written, evidence_invalid, evidence_relocated
        nonlocal total_appended, total_failures
        staged: dict[str, list[dict]] = {}
        tally = harvest(
            result, scope, meta, referents, paths, already=frozenset(already), staged=staged,
            constraints=pack.constraints,
        )
        total_appended += tally["written"]
        total_failures += tally["failures"]
        written += tally["written"]
        evidence_invalid += tally["evidence_invalid"]
        evidence_relocated += tally["evidence_relocated"]

        result_ids = {*result.responses, *(str(row.get("custom_id", "")) for row in result.failures)}
        successful: set[str] = set()
        if tally["written"]:
            for custom_id in result.responses:
                speech = scope.get(custom_id)
                if speech is not None and tally["written"] == len(speech.occurrences):
                    covered.add(speech.filename)
                    successful.add(custom_id)
        for custom_id in result.responses:
            speech = scope.get(custom_id)
            if speech is not None and speech.filename in covered:
                successful.add(custom_id)
        outstanding_ids.difference_update(successful)
        outstanding_ids.update(result_ids - successful)

        manifest = annotate.write_manifest(
            paths["manifest"],
            manifest,
            meta=meta,
            referents_sha256=referents_sha256,
            mode=mode,
            limit=args.limit,
            batch_ids=batch_ids,
            planned_requests=len(speeches),
            planned_occurrences=planned_occurrences,
            requests=result.requests,
            returned=annotate.fresh_returns(result.responses, answered),
            complete=len(covered),
            written=written,
            parse_failures=len(outstanding_ids),
            evidence_invalid=evidence_invalid,
            evidence_relocated=evidence_relocated,
            usage={key: tally[key] for key in EMPTY_USAGE},
            runtime=runtime,
            truncations=tally["truncations"],
            pass_id=pass_id,
            source_commit=source_commit,
            persist=False,
        )
        manifest["identity_sha256"] = identity_digest
        manifest["probe_sha256"] = identity["probe_sha256"]
        run_store.commit(directory, staged, manifest)

    use_batch = bool(getattr(args, "batch", False))
    if use_batch and mode != "mistral":
        console.fail("--batch is supported only with the Mistral API backend (MISTRAL_BASE_URL)")
    if use_batch:
        mode = "mistral-batch"

    if not remaining and not getattr(args, "poll", None):
        console.step("Nothing left to ask")
        checkpoint(Outcome())
    elif use_batch:
        api = client()
        assert isinstance(api, _MistralClient)
        poll_arg = getattr(args, "poll", None)
        no_wait = bool(getattr(args, "no_wait", False))
        poll_interval = float(getattr(args, "poll_interval", 15.0))
        if poll_arg is not None:
            if poll_arg == "auto":
                recorded_batches = manifest.get("batch_ids") or []
                if not recorded_batches:
                    console.fail("No batch_ids in manifest.json to poll; submit a batch first")
                job_id = str(recorded_batches[-1])
            else:
                job_id = str(poll_arg)
            console.step(f"Polling Mistral batch job {job_id}")
        else:
            lines = [
                {
                    "custom_id": speech.custom_id,
                    "body": mistral_chat_body(
                        llm.request_body(
                            build(speech),
                            model=args.model,
                            reasoning_effort=args.reasoning_effort,
                            max_output_tokens=annotate.output_ceiling(speech, MAX_OUTPUT_TOKENS),
                            reasoning_location=args.reasoning_location,
                            temperature=args.temperature,
                            top_p=args.top_p,
                        )
                    ),
                }
                for speech in remaining
            ]
            console.step(f"Submitting {len(lines):,} speeches to Mistral Batch API (50% off)")
            file_id = api.responses.upload_batch_file(lines)
            job = api.responses.create_batch_job(
                file_id,
                model=args.model,
                metadata={"run_id": args.run_id, "prompt_sha256": pack.sha256[:12]},
            )
            job_id = str(job["id"])
            console.info(f"batch job {job_id} queued (file {file_id})")
            checkpoint(Outcome(requests=len(lines)), batch_ids=[job_id])
            if no_wait:
                console.info(f"resume with --batch --poll {job_id}")
                return

        while True:
            status_doc = api.responses.get_batch_job(job_id)
            state = str(status_doc.get("status") or "")
            done_n = status_doc.get("completed_requests", 0)
            total_n = status_doc.get("total_requests", len(remaining))
            console.info(f"batch {job_id}: {state} ({done_n}/{total_n})")
            if state not in ("QUEUED", "RUNNING", "CANCELLATION_REQUESTED"):
                break
            if no_wait:
                return
            time.sleep(poll_interval)
        if state != "SUCCESS":
            console.fail(f"Mistral batch job {job_id} ended with status {state}")

        raw_file = raw / f"batch-{job_id}.jsonl"
        out_rows = (
            api.responses.download_file_jsonl(str(status_doc["output_file"]))
            if status_doc.get("output_file")
            else []
        )
        err_rows = (
            api.responses.download_file_jsonl(str(status_doc["error_file"]))
            if status_doc.get("error_file")
            else []
        )
        for row in out_rows:
            cid = str(row.get("custom_id") or "")
            resp = row.get("response") if isinstance(row.get("response"), dict) else {}
            status_code = int(resp.get("status_code") or 0)
            body = resp.get("body") if isinstance(resp.get("body"), dict) else {}
            if status_code == 200 and body:
                converted = mistral_to_responses(body)
                model_runs.append_rows(
                    raw_file,
                    [{"custom_id": cid, "response": {"status_code": 200, "body": converted}}],
                )
                checkpoint(Outcome(responses={cid: converted}), batch_ids=[job_id])
            else:
                checkpoint(
                    Outcome(
                        failures=[
                            {
                                "custom_id": cid,
                                "kind": "transport_refusal",
                                "reason": f"HTTP {status_code}: {body}"[:300],
                                "batch": job_id,
                            }
                        ]
                    ),
                    batch_ids=[job_id],
                )
        for row in err_rows:
            cid = str(row.get("custom_id") or "")
            checkpoint(
                Outcome(
                    failures=[
                        {
                            "custom_id": cid,
                            "kind": "transport_refusal",
                            "reason": str(row.get("error") or row)[:300],
                            "batch": job_id,
                        }
                    ]
                ),
                batch_ids=[job_id],
            )
    else:
        console.step(f"Asking {len(remaining):,} speeches directly ({args.concurrency} at a time)")
        live(
            client(),
            remaining,
            build,
            model=args.model,
            effort=args.reasoning_effort,
            reasoning_location=args.reasoning_location,
            temperature=args.temperature,
            top_p=args.top_p,
            workers=args.concurrency,
            raw=raw,
            on_result=checkpoint,
        )

    console.step("Validated and written")
    console.info(f"{total_appended:,} rows appended to {rel(paths['annotations'])}")
    if total_failures:
        console.warn(f"{total_failures} speeches refused; see {rel(paths['failures'])}")

    console.step("Run")
    located = written - int(manifest["evidence_invalid"])
    console.table(
        [
            ("run", manifest["run_id"]),
            ("model", manifest["model"]),
            ("reasoning effort", manifest["reasoning_effort"]),
            ("prompt", f"v{manifest['prompt_version']} {manifest['prompt_sha256'][:12]}"),
            ("speeches", f"{len(covered):,} of {len(speeches):,} complete"),
            ("occurrences", f"{written:,} of {planned_occurrences:,} annotated"),
            ("refused", f"{len(outstanding_ids)} speeches"),
            ("evidence located", f"{located:,} of {written:,}"),
            ("of those relocated", f"{manifest['evidence_relocated']:,}"),
            ("requests", f"{manifest['requests']['sent']:,} sent over "
             f"{len(manifest['passes'])} pass(es)"),
            ("tokens", json.dumps(manifest["usage"])),
            ("status", manifest["status"]),
        ]
    )
    if manifest["status"] == "complete":
        console.info(
            f"commit {rel(directory)}, then add {args.run_id} to {rel(PUBLISHED_RUNS)} to publish it"
        )
    else:
        console.info(f"resume with --run-id {args.run_id} and the same model settings")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True, help="e.g. 2026-09-05-qwen-pilot")
    parser.add_argument(
        "--model",
        required=True,
        help="exact served model id, recorded verbatim in every row and the manifest",
    )
    parser.add_argument(
        "--reasoning-effort",
        required=True,
        choices=("low", "medium", "high", "xhigh", "max"),
        help="model-specific requested level; no implicit default",
    )
    parser.add_argument(
        "--reasoning-location",
        required=True,
        choices=("request", "chat_template_kwargs", "enable_thinking"),
        help="where this model's template reads reasoning_effort",
    )
    parser.add_argument("--limit", type=int, help="pilot: the first N genocide-bearing speeches")
    parser.add_argument("--batch-plan", type=Path, help="immutable speech assignment plan")
    parser.add_argument("--batch-index", type=int, help="zero-based batch index")
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="write under data/interim/model_annotation_smoke; requires --limit",
    )
    parser.add_argument(
        "--retry-failures", action="store_true", help="re-ask only previously refused speeches"
    )
    parser.add_argument("--concurrency", type=int, default=4, help="requests in flight")
    parser.add_argument("--temperature", type=float, required=True, help="sampling temperature")
    parser.add_argument("--top-p", type=float, required=True, help="nucleus-sampling probability")
    parser.add_argument(
        "--batch",
        action="store_true",
        help="submit through Mistral's Batch API (50%% off; requires MISTRAL_BASE_URL)",
    )
    parser.add_argument(
        "--poll",
        nargs="?",
        const="auto",
        default=None,
        metavar="JOB_ID",
        help="poll/collect an existing Mistral batch job (default: latest batch_id in manifest)",
    )
    parser.add_argument(
        "--no-wait",
        action="store_true",
        help="return after submitting (or checking) a Mistral batch job",
    )
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=15.0,
        help="seconds between Mistral batch job status polls (default: 15)",
    )
    run(parser.parse_args())


if __name__ == "__main__":
    console.main(main)
