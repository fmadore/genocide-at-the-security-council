"""Mistral Batch jobs: submitting one, waiting for it, collecting its answers.

Not `annotation_batches`, which divides a run between Slurm jobs of our own.

A job is paid for when the server creates it, so the manifest lists each one
under `batch_jobs`, in submission order, and a run with a job still to collect
submits no other. An entry is written before the server is asked for the job,
and completed as soon as it answers: whatever interrupts the command, the job
is either on record or can be found by the file it was made from.

    id            the server's id; null until it is known
    file_id       the uploaded request file
    submitted_at  when the job was asked for
    state         the last status seen, or UNCONFIRMED or ABANDONED
    collected     whether every answer it gave is on disk
    requests      speeches asked about
    body_sha256   digest of the uploaded file, which is the wire body
    answered_by   answers by the model name the server returned

A job that ends early is collected like any other, and only then reported.
"""

from __future__ import annotations

import hashlib
import time
from collections import Counter
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from . import console, model_runs
from .annotate import Outcome
from .annotation_runtime import RunRecord, served_names
from .annotation_transport import (
    HostedError,
    UnconfirmedJob,
    batch_payload,
    mistral_to_responses,
)

WAITING: Final = frozenset({"QUEUED", "RUNNING", "CANCELLATION_REQUESTED"})
ENDED: Final = frozenset({"SUCCESS", "FAILED", "TIMEOUT_EXCEEDED", "CANCELLED", "EXPIRED"})
UNCONFIRMED: Final = "UNCONFIRMED"
ABANDONED: Final = "ABANDONED"

Job = dict[str, Any]


def label(job: Job) -> str:
    """What a job is called on the command line: its id, or its file's until it has one."""
    return str(job["id"] or job["file_id"])


def uncollected(record: RunRecord) -> list[Job]:
    """The jobs that may still hold paid answers, oldest first."""
    return [job for job in record.jobs if not job["collected"] and job["state"] != ABANDONED]


def submit(
    api: Any,
    record: RunRecord,
    lines: Sequence[dict[str, object]],
    *,
    model: str,
    metadata: dict[str, str],
) -> Job:
    """Upload the requests and create one job, which is on record throughout."""
    payload = batch_payload(lines)
    try:
        file_id = api.upload_batch_file(payload)
    except HostedError as error:
        raise console.Refusal(
            "The request file was not uploaded; no job was created", [str(error)]
        ) from error
    job: Job = {
        "id": None,
        "file_id": file_id,
        "submitted_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "state": UNCONFIRMED,
        "collected": False,
        "requests": len(lines),
        "body_sha256": hashlib.sha256(payload).hexdigest(),
        "answered_by": {},
    }
    record.jobs.append(job)
    record.checkpoint(Outcome())
    try:
        created = api.create_batch_job(file_id, model=model, metadata=metadata)
    except UnconfirmedJob as error:
        raise console.Refusal(
            "Mistral did not confirm the job, which may exist and be charged for",
            [
                str(error),
                f"nothing was sent twice; --batch --poll looks for the job made from {file_id}",
            ],
        ) from error
    except HostedError as error:
        record.jobs.remove(job)
        record.checkpoint(Outcome())
        raise console.Refusal("Mistral refused the job; none was created", [str(error)]) from error
    _confirm(record, job, created)
    console.info(f"batch job {job['id']} queued (file {file_id})")
    return job


def _confirm(record: RunRecord, job: Job, document: Job) -> None:
    """Put the server's id on a recorded job. This is when its requests count as sent."""
    job["id"] = str(document["id"])
    job["state"] = str(document.get("status") or "")
    record.checkpoint(Outcome(requests=int(job["requests"])))


def targets(api: Any, record: RunRecord, poll: str | None, *, metadata: dict[str, str]) -> list[Job]:
    """The jobs to collect: the one `--poll` names, or every one not collected yet."""
    try:
        if poll is not None and poll != "auto":
            return [_named(api, record, poll, metadata)]
        for job in uncollected(record):
            if job["id"] is None:
                _look_up(api, record, job)
    except HostedError as error:
        raise console.Refusal(
            "Mistral could not be asked about this run's jobs",
            [str(error), "nothing was submitted; try again later"],
        ) from error
    return uncollected(record)


def _look_up(api: Any, record: RunRecord, job: Job) -> None:
    found = api.find_batch_job(job["file_id"])
    if found is None:
        raise console.Refusal(
            f"No job made from {job['file_id']} is listed, but its creation was never refused",
            [
                "check the Mistral console; a job listed there is collected with --poll JOB_ID",
                f"if there is none, --abandon-job {job['file_id']} lets --batch submit again",
            ],
        )
    _confirm(record, job, found)
    console.info(f"found the unconfirmed job: {job['id']}")


def _named(api: Any, record: RunRecord, name: str, metadata: dict[str, str]) -> Job:
    """A recorded job, or one the server holds for this run that is not on record.

    Speech ids are the same in every run, so another run's job would validate
    here; the metadata a job was created with says whose it is.
    """
    for job in record.jobs:
        if job["id"] == name:
            return job
    document = api.get_batch_job(name)
    for job in record.jobs:
        if job["id"] is None and job["file_id"] in (document.get("input_files") or []):
            _confirm(record, job, document)
            return job
    given = document.get("metadata") or {}
    if any(given.get(key) != value for key, value in metadata.items()):
        raise console.Refusal(
            f"Batch job {name} is not this run's",
            [f"it was created with {given}, not {metadata}"],
        )
    job = {
        "id": None,
        "file_id": str((document.get("input_files") or [""])[0]),
        "submitted_at": None,
        "state": UNCONFIRMED,
        "collected": False,
        "requests": int(document.get("total_requests") or 0),
        "body_sha256": None,
        "answered_by": {},
    }
    record.jobs.append(job)
    _confirm(record, job, document)
    return job


def abandon(record: RunRecord, name: str) -> None:
    """Give up on a job by hand, so that another can be submitted."""
    for job in uncollected(record):
        if label(job) == name:
            job["state"] = ABANDONED
            record.checkpoint(Outcome())
            console.warn(f"batch job {name} abandoned; its answers, if any, are paid for and lost")
            return
    waiting = ", ".join(label(job) for job in uncollected(record)) or "none"
    raise console.Refusal(f"No uncollected batch job {name}", [f"uncollected: {waiting}"])


def follow(
    api: Any, record: RunRecord, jobs: Sequence[Job], *, raw: Path, wait: bool, interval: float
) -> int:
    """Wait for each job to end and collect it. How many of them had ended.

    Without `wait`, a job still running is reported and left for a later call.
    """
    ended = 0
    early: list[str] = []
    for job in jobs:
        console.step(f"Polling Mistral batch job {job['id']}")
        try:
            status = _await_end(api, record, job, wait=wait, interval=interval)
            if status is None:
                continue
            collected = _collect(api, record, job, status, raw)
        except HostedError as error:
            advice = [str(error), "the job is on record; collect it with --batch --poll"]
            if error.status == 404:
                advice.append(f"if the server has lost it, --abandon-job {job['id']} gives it up")
            raise console.Refusal(
                f"Batch job {job['id']} was not collected", advice
            ) from error
        ended += 1
        console.info(f"batch {job['id']}: {collected:,} new answers and refusals recorded")
        if job["state"] != "SUCCESS":
            early.append(f"{job['id']} ended with status {job['state']}")
            early += [f"the server says: {error}"[:300] for error in status.get("errors") or []]
    if early:
        raise console.Refusal(
            "Not every Mistral batch job ran to its end",
            [
                *early,
                "every answer given before that is collected; "
                "--batch submits the speeches still without one",
            ],
        )
    return ended


def _await_end(
    api: Any, record: RunRecord, job: Job, *, wait: bool, interval: float
) -> Job | None:
    while True:
        status = api.get_batch_job(job["id"])
        state = str(status.get("status") or "")
        done = status.get("completed_requests") or 0
        total = status.get("total_requests") or job.get("requests")
        console.info(f"batch {job['id']}: {state} ({done}/{total})")
        if state in ENDED:
            return status
        if state not in WAITING:
            # Taking it for an ending would let the next --batch pay again.
            raise HostedError(f"unknown batch job status {state!r}")
        if state != job["state"]:
            job["state"] = state
            record.checkpoint(Outcome())
        if not wait:
            return None
        time.sleep(interval)


def _collect(api: Any, record: RunRecord, job: Job, status: Job, raw: Path) -> int:
    """Record the answers of an ended job that are not on record yet.

    Everything is downloaded before anything is written. Each answer is then
    committed on its own, and the last one together with `collected`, so an
    interrupted collection is finished by running it again, and running a
    finished one again writes nothing.
    """
    if not status.get("output_file") and int(status.get("succeeded_requests") or 0) > 0:
        raise HostedError(
            f"it reports {status['succeeded_requests']} answers but names no file that holds them; "
            f"if it never does, --abandon-job {job['id']} gives them up"
        )
    rows: list[Job] = []
    for name in ("output_file", "error_file"):
        if status.get(name):
            rows += api.download_file_jsonl(str(status[name]))

    identifier = str(job["id"])
    seen = record.settled(identifier)
    fresh: list[tuple[str, Outcome]] = []
    for row in rows:
        custom_id = str(row.get("custom_id") or "")
        if custom_id not in seen:
            seen.add(custom_id)
            fresh.append((custom_id, _outcome(custom_id, row)))

    job["state"] = str(status["status"])
    for position, (custom_id, outcome) in enumerate(fresh, start=1):
        for body in outcome.responses.values():
            model_runs.append_rows(
                raw / f"batch-{identifier}.jsonl",
                [{"custom_id": custom_id, "response": {"status_code": 200, "body": body}}],
            )
        names = Counter(job.get("answered_by") or {}) + served_names(outcome)
        job["answered_by"] = dict(sorted(names.items()))
        job["collected"] = job["collected"] or position == len(fresh)
        record.checkpoint(outcome, batch=identifier)
    if not job["collected"]:
        job["collected"] = True
        record.checkpoint(Outcome())
    return len(fresh)


def _outcome(custom_id: str, row: Job) -> Outcome:
    """One line of a job's output or error file: an answer, or why there is none."""
    response = row.get("response")
    response = response if isinstance(response, dict) else {}
    body = response.get("body")
    if response.get("status_code") == 200 and isinstance(body, dict) and body:
        try:
            return Outcome(responses={custom_id: mistral_to_responses(body)})
        except (AttributeError, TypeError, ValueError) as error:
            reason = f"unreadable completion: {error}"
    elif response:
        reason = f"HTTP {response.get('status_code')}: {row.get('error') or body}"
    else:
        reason = str(row.get("error") or row)
    return Outcome(
        failures=[{"custom_id": custom_id, "kind": "transport_refusal", "reason": reason[:300]}]
    )
