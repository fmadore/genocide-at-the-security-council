"""How step 14 and its probes reach a model: one client per backend, one answer shape.

vLLM is reached through the optional OpenAI client, imported only when it is
needed; Ollama and Mistral through the standard library, so the locked
environment needs no overlay. Every client offers `responses.create`, takes the
body `lib.llm.request_body` builds and returns a Responses API document, so
nothing past this module knows which server answered.

The base URL is read from the environment, never from an argument: see
`14_llm_annotate.py`.
"""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from . import annotate, console, llm, model_runs
from .annotate import Builder, Outcome, Speech

#: The server is launched with a 65,536-token context. The output bound remains
#: generous but cannot claim more room than that shared window provides.
MAX_OUTPUT_TOKENS: Final = 65_536

EMPTY_USAGE = {
    "input_tokens": 0,
    "output_tokens": 0,
    "reasoning_tokens": 0,
    "cached_tokens": 0,
}


class ResponseTruncated(ValueError):
    """The server reached the output cap before an answer existed."""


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


def mistral_chat_body(responses_body: Mapping[str, Any]) -> dict[str, object]:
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


def mistral_to_responses(chat_body: Mapping[str, Any]) -> dict[str, object]:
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

    reported = chat_body.get("usage")
    raw_usage: dict[str, Any] = reported if isinstance(reported, dict) else {}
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


class MistralClient:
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


def client(timeout: float = 3600.0) -> Any:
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
        return MistralClient(os.environ["MISTRAL_BASE_URL"], api_key, timeout=timeout)
    from openai import OpenAI

    return OpenAI(base_url=os.environ["VLLM_BASE_URL"], api_key="not-used", timeout=timeout)


def output_text(body: Mapping[str, Any]) -> str:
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


def reasoning_chars(body: Mapping[str, Any]) -> int:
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
    api: Any,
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
                failure: dict[str, object] = {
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
