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
import time
import urllib.error
import urllib.request
import uuid
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from http.client import HTTPException
from ipaddress import ip_address
from pathlib import Path
from typing import Any, Final, TypeVar
from urllib.parse import quote, urlsplit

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


# --- Mistral over HTTP --------------------------------------------------------

#: How often an answer the server could not give now is asked for, in all, and
#: the wait before the second, third, ... attempt: about a minute altogether.
ATTEMPTS: Final = 7
BACKOFF_SECONDS: Final = (1.0, 2.0, 4.0, 8.0, 16.0, 32.0)
#: A `Retry-After` longer than this ends the command instead of holding it: the
#: job is on record, and polling again later costs nothing.
LONGEST_WAIT_SECONDS: Final = 900.0

#: Socket timeouts. A chat completion can think for the better part of an hour;
#: a status check that is silent for two minutes is a dead connection.
STATUS_TIMEOUT: Final = 120.0
FILE_TIMEOUT: Final = 600.0

T = TypeVar("T")


class HostedError(RuntimeError):
    """A hosted request that brought back nothing usable.

    `status` is None when no complete answer arrived at all, which leaves open
    whether the server acted on the request.
    """

    def __init__(
        self, message: str, *, status: int | None = None, retry_after: float | None = None
    ) -> None:
        super().__init__(message)
        self.status = status
        self.retry_after = retry_after

    @property
    def transient(self) -> bool:
        """Whether the same request may succeed later."""
        return self.status is None or self.status in (408, 429) or self.status >= 500

    @property
    def refused(self) -> bool:
        """Whether the server read the request and turned it down, doing nothing."""
        return self.status is not None and 400 <= self.status < 500 and self.status != 408


class UnconfirmedJob(HostedError):
    """A job was asked for, and nothing says whether the server created it."""


def retry_after_seconds(value: str | None, now: datetime | None = None) -> float | None:
    """A `Retry-After` header as seconds from now: a number, or an HTTP date."""
    text = (value or "").strip()
    if text.isascii() and text.isdigit():
        return float(text)
    try:
        when = parsedate_to_datetime(text)
    except ValueError:
        return None
    if when.tzinfo is None:
        when = when.replace(tzinfo=UTC)
    return max(0.0, (when - (now or datetime.now(UTC))).total_seconds())


def hosted_url_problem(url: str) -> str:
    """Why a base URL must not be sent an API key, or the empty string.

    Plain HTTP would put the key and the corpus on the wire in clear, so it is
    accepted only for this machine, where the tests' server listens. The URL is
    also written into the run's manifest, so it cannot carry a password.
    """
    try:
        parts = urlsplit(url)
        host = parts.hostname or ""
    except ValueError:
        return "it is not a URL"
    if not host or parts.scheme not in ("http", "https"):
        return "it is not an http(s) URL"
    if parts.username is not None or parts.password is not None:
        return "it carries credentials, and the manifest records it"
    if parts.scheme == "http" and not _is_loopback(host):
        return "plain http would send the API key in clear; use https"
    return ""


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ip_address(host).is_loopback
    except ValueError:
        return False


def _document(payload: bytes) -> dict[str, Any]:
    document = json.loads(payload)
    if not isinstance(document, dict):
        raise ValueError("not a JSON object")
    return document


def _identified(payload: bytes) -> dict[str, Any]:
    document = _document(payload)
    if not document.get("id"):
        raise ValueError("no id")
    return document


def _json_lines(payload: bytes) -> list[dict[str, Any]]:
    """The rows of a JSONL file.

    Split on newlines only: `str.splitlines` also breaks at U+2028 and U+0085,
    which JSON leaves unescaped inside a string.
    """
    return [_document(line) for line in payload.split(b"\n") if line.strip()]


def batch_payload(lines: Sequence[dict[str, object]]) -> bytes:
    """The JSONL file one batch job is made of, byte for byte."""
    return ("\n".join(json.dumps(line, ensure_ascii=False) for line in lines) + "\n").encode("utf-8")


class _MistralResponses:
    def __init__(self, base_url: str, api_key: str, timeout: float) -> None:
        self._root = re.sub(r"/v1/?$", "", base_url.rstrip("/"))
        self._api_key = api_key
        self._timeout = timeout

    def _send(
        self,
        method: str,
        path: str,
        read: Callable[[bytes], T],
        *,
        data: bytes | None,
        content_type: str,
        timeout: float,
    ) -> T:
        url = f"{self._root}{path}"
        request = urllib.request.Request(url, data=data, method=method)
        # Unredirected, so that a download handed over to a storage host does
        # not take the key there.
        request.add_unredirected_header("Authorization", f"Bearer {self._api_key}")
        if data is not None:
            request.add_header("Content-Type", content_type)
        try:
            with urllib.request.urlopen(request, timeout=min(timeout, self._timeout)) as response:
                payload = response.read()
        except urllib.error.HTTPError as error:
            try:
                detail = error.read().decode("utf-8", errors="replace")
            except (OSError, HTTPException):
                detail = ""
            detail = detail.replace(self._api_key, "[key]")[:400]
            raise HostedError(
                f"HTTP {error.code} from {url}: {detail}",
                status=error.code,
                retry_after=retry_after_seconds(error.headers.get("Retry-After")),
            ) from error
        except (OSError, HTTPException) as error:
            reason = getattr(error, "reason", None) or error
            raise HostedError(
                f"no answer from {url}: {type(error).__name__}: {reason}"
            ) from error
        try:
            return read(payload)
        except ValueError as error:
            raise HostedError(f"unreadable answer from {url}: {error}") from error

    def _patiently(
        self,
        method: str,
        path: str,
        read: Callable[[bytes], T],
        *,
        data: bytes | None = None,
        content_type: str = "application/json",
        timeout: float = FILE_TIMEOUT,
    ) -> T:
        """A request that costs nothing to repeat, repeated while the server is busy."""
        for backoff in (*BACKOFF_SECONDS, None):
            try:
                return self._send(
                    method, path, read, data=data, content_type=content_type, timeout=timeout
                )
            except HostedError as error:
                if backoff is None or not error.transient:
                    raise
                wait = error.retry_after or backoff
                if wait > LONGEST_WAIT_SECONDS:
                    raise
                console.warn(f"{error}; trying again in {wait:.0f} s")
                time.sleep(wait)
        raise AssertionError("unreachable")  # pragma: no cover

    def create(self, **kwargs: object) -> _JsonResponse:
        """One paid completion. Never repeated here: a failure is recorded as one."""
        body = dict(kwargs)
        extra = body.pop("extra_body", None)
        if isinstance(extra, dict):
            body.update(extra)
        answer = self._send(
            "POST",
            "/v1/chat/completions",
            _document,
            data=json.dumps(mistral_chat_body(body)).encode("utf-8"),
            content_type="application/json",
            timeout=self._timeout,
        )
        return _JsonResponse(mistral_to_responses(answer))

    def upload_batch_file(self, payload: bytes) -> str:
        """Upload a JSONL batch file to `/v1/files` (`purpose=batch`) via stdlib multipart."""
        boundary = f"----unscbatch{uuid.uuid4().hex}"
        parts = [
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"purpose\"\r\n\r\nbatch\r\n".encode(),
            (
                f"--{boundary}\r\n"
                'Content-Disposition: form-data; name="file"; filename="requests.jsonl"\r\n'
                "Content-Type: application/jsonl\r\n\r\n"
            ).encode()
            + payload
            + b"\r\n",
            f"--{boundary}--\r\n".encode(),
        ]
        document = self._patiently(
            "POST",
            "/v1/files",
            _identified,
            data=b"".join(parts),
            content_type=f"multipart/form-data; boundary={boundary}",
        )
        return str(document["id"])

    def create_batch_job(
        self, file_id: str, *, model: str, metadata: dict[str, str] | None = None
    ) -> dict[str, Any]:
        """Create a paid job, asking exactly once.

        An answer that never arrived may still have created the job, and asking
        again would pay for a second one, so that case is raised as
        :class:`UnconfirmedJob` for the caller to look up.
        """
        payload: dict[str, object] = {
            "input_files": [file_id],
            "model": model,
            "endpoint": "/v1/chat/completions",
        }
        if metadata:
            payload["metadata"] = metadata
        try:
            return self._send(
                "POST",
                "/v1/batch/jobs",
                _identified,
                data=json.dumps(payload).encode("utf-8"),
                content_type="application/json",
                timeout=FILE_TIMEOUT,
            )
        except HostedError as error:
            if error.refused:
                raise
            raise UnconfirmedJob(str(error), status=error.status) from error

    def get_batch_job(self, job_id: str) -> dict[str, Any]:
        path = f"/v1/batch/jobs/{quote(job_id, safe='')}"
        return self._patiently("GET", path, _document, timeout=STATUS_TIMEOUT)

    def find_batch_job(self, file_id: str) -> dict[str, Any] | None:
        """The job made from one uploaded file, if the server lists any."""
        for page in range(1_000):
            path = f"/v1/batch/jobs?page={page}&page_size=100"
            jobs = self._patiently("GET", path, _document, timeout=STATUS_TIMEOUT).get("data")
            if not jobs:
                break
            for job in jobs:
                if file_id in (job.get("input_files") or []):
                    return job
        return None

    def download_file_jsonl(self, file_id: str) -> list[dict[str, Any]]:
        return self._patiently("GET", f"/v1/files/{quote(file_id, safe='')}/content", _json_lines)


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
        # `http.client` quotes a header it cannot send in its error, and with it the key.
        if not api_key.isascii() or not api_key.isprintable() or " " in api_key:
            console.fail("MISTRAL_API_KEY holds a character no API key has; check how it is quoted")
        base_url = os.environ["MISTRAL_BASE_URL"]
        if problem := hosted_url_problem(base_url):
            console.fail("MISTRAL_BASE_URL is refused", [problem])
        return MistralClient(base_url, api_key, timeout=timeout)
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
    top_k: int | None = None,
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
            top_k=top_k,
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
