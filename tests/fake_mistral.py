"""A stand-in for Mistral's API on a loopback port, for the hosted-batch tests.

It keeps the files and jobs it is sent, answers every request it can read with
labels the validator accepts, and misbehaves on demand: `faults` holds, per
route, what the next calls get instead of an answer. Nothing here is a mock of
this repository's code, so what the tests run is the code a paid run runs.
"""

from __future__ import annotations

import json
import re
import threading
from collections import defaultdict, deque
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

SERVED = "mistral-5-0-flash-2612"

#: Reported reasoning per level, so that the ladder probe sees a ladder.
REASONING = {"low": 10, "high": 100, "max": 1000}

_OCCURRENCE = re.compile(r'^\[(\d+)\] characters \d+-\d+, matched text: ".*"\n    sentence: (.*)$', re.M)


def labels(user: str) -> str:
    """An answer the validator accepts, for the occurrences a request lists."""
    return json.dumps(
        {
            "occurrences": [
                {
                    "ordinal": int(ordinal),
                    "verdict": "true_positive",
                    "quotation": "not_quoted",
                    "concrete_case": "yes",
                    "speaker_position": "asserts",
                    "function": ["accusation_or_qualification"],
                    "referent": "holocaust",
                    "proposed_referent": "",
                    "referent_source": "passage",
                    "accused_actor": "",
                    "victim_group": "",
                    "own_state_accused": "no",
                    "salience": "substantive",
                    "evidence_quote": sentence,
                    "rationale": "The passage names it.",
                }
                for ordinal, sentence in _OCCURRENCE.findall(user)
            ]
        }
    )


@dataclass
class Job:
    """One batch job, and how it ends."""

    id: str
    lines: list[dict[str, Any]]
    document: dict[str, Any]
    #: Statuses the next checks report; the last one stays.
    states: list[str] = field(default_factory=lambda: ["SUCCESS"])
    #: How many lines were answered before the job ended; None is all of them.
    answered: int | None = None
    #: custom_ids the server refused, reported in the error file.
    refused: tuple[str, ...] = ()
    #: custom_ids answered with something the validator refuses.
    invalid: tuple[str, ...] = ()


class FakeMistral:
    """The server, its record of what it was asked, and its planned faults."""

    def __init__(self) -> None:
        self.calls: list[tuple[str, str]] = []
        self.keys: set[str | None] = set()
        self.chats = 0
        self.files: dict[str, bytes] = {}
        self.jobs: dict[str, Job] = {}
        #: Ids the next jobs get, and what each new job is set to do.
        self.job_ids: deque[str] = deque()
        self.plans: deque[dict[str, Any]] = deque()
        #: Per route: a status, a (status, headers) pair, "drop" to hang up
        #: before doing anything, "drop-after" to hang up once it is done, or
        #: "cut" to send half the body.
        self.faults: dict[str, deque[Any]] = defaultdict(deque)
        self.served_model: str | None = SERVED
        fake = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                pass

            def do_GET(self) -> None:
                fake.handle(self, "GET", b"")

            def do_POST(self) -> None:
                fake.handle(self, "POST", self.rfile.read(int(self.headers["Content-Length"])))

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.server.daemon_threads = True
        self.url = f"http://127.0.0.1:{self.server.server_port}"
        self.thread = threading.Thread(target=self.server.serve_forever, args=(0.01,), daemon=True)

    def __enter__(self) -> FakeMistral:
        self.thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        self.server.shutdown()
        self.server.server_close()

    def count(self, route: str) -> int:
        return sum(1 for name, _ in self.calls if name == route)

    # --- HTTP ---------------------------------------------------------------

    def handle(self, request: BaseHTTPRequestHandler, method: str, body: bytes) -> None:
        parts = urlsplit(request.path)
        self.keys.add(request.headers.get("Authorization"))
        route, detail = self.route(method, parts.path)
        self.calls.append((route, detail))
        fault = self.faults[route].popleft() if self.faults[route] else None
        if fault == "drop":
            request.close_connection = True
            return
        if isinstance(fault, int):
            fault = (fault, {})
        if isinstance(fault, tuple):
            self.send(request, fault[0], b'{"message": "not now"}', fault[1])
            return
        status, payload = getattr(self, f"do_{route}")(detail, body, parse_qs(parts.query))
        if fault == "drop-after":
            request.close_connection = True
            return
        self.send(request, status, payload, {}, cut=fault == "cut")

    @staticmethod
    def route(method: str, path: str) -> tuple[str, str]:
        for name, verb, pattern in (
            ("chat", "POST", r"/v1/chat/completions()"),
            ("upload", "POST", r"/v1/files()"),
            ("download", "GET", r"/v1/files/([^/]+)/content"),
            ("create", "POST", r"/v1/batch/jobs()"),
            ("list", "GET", r"/v1/batch/jobs()"),
            ("status", "GET", r"/v1/batch/jobs/([^/]+)"),
        ):
            if verb == method and (match := re.fullmatch(pattern, path)):
                return name, match[1]
        return "unknown", path

    @staticmethod
    def send(
        request: BaseHTTPRequestHandler,
        status: int,
        payload: bytes,
        headers: dict[str, str],
        cut: bool = False,
    ) -> None:
        request.send_response(status)
        for name, value in headers.items():
            request.send_header(name, value)
        request.send_header("Content-Length", str(len(payload)))
        request.end_headers()
        request.wfile.write(payload[: len(payload) // 2] if cut else payload)
        request.close_connection = True

    # --- What each route does -----------------------------------------------

    def do_unknown(self, path: str, body: bytes, query: dict) -> tuple[int, bytes]:
        return 404, b'{"message": "no such route"}'

    def do_chat(self, _: str, body: bytes, query: dict) -> tuple[int, bytes]:
        self.chats += 1
        return 200, json.dumps(self.completion(json.loads(body))).encode()

    def do_upload(self, _: str, body: bytes, query: dict) -> tuple[int, bytes]:
        content = body.split(b"Content-Type: application/jsonl\r\n\r\n", 1)[1]
        name = f"file-{len(self.files) + 1}"
        self.files[name] = content.rsplit(b"\r\n--", 1)[0]
        return 200, json.dumps({"id": name}).encode()

    def do_create(self, _: str, body: bytes, query: dict) -> tuple[int, bytes]:
        asked = json.loads(body)
        lines = [
            json.loads(line)
            for name in asked["input_files"]
            for line in self.files[name].decode("utf-8").split("\n")
            if line
        ]
        name = self.job_ids.popleft() if self.job_ids else f"job-{len(self.jobs) + 1}"
        plan = self.plans.popleft() if self.plans else {}
        document = {**asked, "id": name, "object": "batch", "total_requests": len(lines)}
        self.jobs[name] = Job(name, lines, document, **plan)
        return 200, json.dumps({**document, "status": "QUEUED"}).encode()

    def do_list(self, _: str, body: bytes, query: dict) -> tuple[int, bytes]:
        page, size = int(query["page"][0]), int(query["page_size"][0])
        newest = [job.document for job in reversed(self.jobs.values())]
        data = newest[page * size : (page + 1) * size]
        return 200, json.dumps({"object": "list", "data": data, "total": len(newest)}).encode()

    def do_status(self, name: str, body: bytes, query: dict) -> tuple[int, bytes]:
        job = self.jobs.get(name)
        if job is None:
            return 404, b'{"message": "no such job"}'
        state = job.states.pop(0) if len(job.states) > 1 else job.states[0]
        ended = state not in ("QUEUED", "RUNNING", "CANCELLATION_REQUESTED")
        out, err = self.results(job)
        return 200, json.dumps(
            {
                **job.document,
                "status": state,
                "completed_requests": len(out) + len(err) if ended else 0,
                "succeeded_requests": len(out) if ended else 0,
                "output_file": f"out-{name}" if ended and out else None,
                "error_file": f"err-{name}" if ended and err else None,
                "errors": [{"message": "why it failed", "count": 1}] if state == "FAILED" else [],
            }
        ).encode()

    def do_download(self, name: str, body: bytes, query: dict) -> tuple[int, bytes]:
        kind, job = name.split("-", 1)
        out, err = self.results(self.jobs[job])
        rows = out if kind == "out" else err
        return 200, "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows).encode()

    # --- Answers --------------------------------------------------------------

    def results(self, job: Job) -> tuple[list[dict], list[dict]]:
        lines = job.lines[: job.answered]
        out = [
            {
                "custom_id": line["custom_id"],
                "response": {
                    "status_code": 200,
                    "body": self.completion(
                        line["body"], "{}" if line["custom_id"] in job.invalid else None
                    ),
                },
            }
            for line in lines
            if line["custom_id"] not in job.refused
        ]
        err = [
            {"custom_id": line["custom_id"], "error": {"message": "refused by the server"}}
            for line in lines
            if line["custom_id"] in job.refused
        ]
        return out, err

    def completion(self, body: dict[str, Any], text: str | None = None) -> dict[str, Any]:
        content = labels(body["messages"][-1]["content"]) if text is None else text
        reasoning = REASONING[body["reasoning_effort"]]
        return {
            "id": "cmpl",
            "model": self.served_model,
            "choices": [
                {"finish_reason": "stop", "message": {"role": "assistant", "content": content}}
            ],
            "usage": {
                "prompt_tokens": 100,
                "completion_tokens": reasoning + 50,
                "completion_tokens_details": {"reasoning_tokens": reasoning},
            },
        }
