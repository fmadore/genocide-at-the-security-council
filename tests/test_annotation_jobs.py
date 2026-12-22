"""Step 14's hosted path, run end to end against a fake Mistral on this machine.

The probe and the step run as they do for a paid run, over a corpus of five
speeches; only the server and the store's location are not the real ones. Each
test is one way a paid run can go wrong, and what is checked is what it would
have cost: jobs created, completions asked, and answers lost.
"""

from __future__ import annotations

import contextlib
import hashlib
import importlib
import json
import os
import signal
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from email.utils import format_datetime
from pathlib import Path
from typing import Any

import pytest
from conftest import LOOPBACK_ENVIRONMENT, make_speeches, only_loopback
from fake_mistral import SERVED, FakeMistral
from lib import annotate, annotation_jobs, annotation_transport, console, model_runs

pytestmark = pytest.mark.usefixtures("loopback_only")

ROOT = Path(__file__).resolve().parents[1]
KEY = "test-key-never-to-be-written"
MODEL = "mistral-5-0-flash"
SPEECHES = 4


class Run:
    """One run id, driven through the command lines a person types."""

    def __init__(self, server: FakeMistral, data: Path, monkeypatch, capsys) -> None:
        self.server, self.data, self.capsys = server, data, capsys
        self.monkeypatch = monkeypatch
        self.step = importlib.import_module("14_llm_annotate")
        self.probe = importlib.import_module("probe_reasoning")
        self.directory = data / "interim" / "model_annotation_smoke" / "paid"
        self.output = ""

    def _main(self, module, *flags: str) -> int:
        common = ["--run-id", "paid", "--model", MODEL, "--reasoning-location", "request",
                  "--temperature", "1.0", "--top-p", "1.0"]
        self.monkeypatch.setattr(sys, "argv", [module.__name__, *common, *flags])
        try:
            console.main(module.main)
            code = 0
        except SystemExit as stop:
            code = int(stop.code or 0)
        captured = self.capsys.readouterr()
        self.output = captured.out + captured.err
        return code

    def passed_probe(self) -> None:
        assert self._main(self.probe, "--model-revision", "mistral-api", "--levels", "low,high,max",
                          "--speeches", "1", "--spares", "0") == 0, self.output
        self.server.chats = 0
        self.server.calls.clear()

    def __call__(self, *flags: str) -> int:
        return self._main(self.step, "--reasoning-effort", "max", "--limit", str(SPEECHES),
                          "--smoke", *flags)

    @property
    def manifest(self) -> dict[str, Any]:
        return json.loads((self.directory / "manifest.json").read_text(encoding="utf-8"))

    @property
    def jobs(self) -> list[dict[str, Any]]:
        return self.manifest["batch_jobs"]

    def rows(self, name: str = "annotations") -> list[dict[str, Any]]:
        return model_runs.read_rows(self.directory / f"{name}.jsonl")

    def files(self) -> dict[str, bytes]:
        return {path.name: path.read_bytes() for path in sorted(self.directory.iterdir())}


@pytest.fixture
def server():
    with FakeMistral() as fake:
        yield fake


@pytest.fixture
def slept(monkeypatch) -> list[float]:
    """The waits the code asked for, none of which is waited."""
    waits: list[float] = []
    monkeypatch.setattr(annotation_transport.time, "sleep", waits.append)
    return waits


@pytest.fixture
def run(server, slept, tmp_path, monkeypatch, capsys) -> Run:
    return prepared(server, tmp_path, monkeypatch, capsys)


def corpus(data: Path) -> None:
    (data / "derived").mkdir(parents=True)
    make_speeches(
        [
            {"text": f"Mr. President: Speaker {n} rises. This was genocide, plainly. And no "
                     "genocide is forgotten.", "body_start": 15}
            for n in range(SPEECHES + 1)
        ]
    ).to_parquet(data / "derived" / "speeches_norm.parquet")


def prepared(server, tmp_path, monkeypatch, capsys) -> Run:
    corpus(tmp_path)
    interim = tmp_path / "interim"
    for name in ("VLLM_BASE_URL", "OLLAMA_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("MISTRAL_BASE_URL", server.url)
    monkeypatch.setenv("MISTRAL_API_KEY", KEY)
    paid = Run(server, tmp_path, monkeypatch, capsys)
    monkeypatch.setattr(annotate, "SPEECHES_NORM", tmp_path / "derived" / "speeches_norm.parquet")
    monkeypatch.setattr(paid.probe, "PROBES", interim / "model_annotation_probes")
    monkeypatch.setattr(paid.step, "INTERIM", interim)
    monkeypatch.setattr(paid.step, "RAW", interim / "llm_raw")
    monkeypatch.setattr(paid.step, "SMOKE_RUNS", interim / "model_annotation_smoke")
    monkeypatch.setattr(paid.step, "ensure_dirs", lambda: None)
    paid.passed_probe()
    return paid


def ids(server: FakeMistral, job: str) -> list[str]:
    return [line["custom_id"] for line in server.jobs[job].lines]


def test_the_guard_fails_a_test_that_calls_a_real_server() -> None:
    def careless() -> None:
        with pytest.MonkeyPatch.context() as patched, only_loopback(patched):
            client = annotation_transport.MistralClient("https://api.mistral.ai", KEY)
            with contextlib.suppress(annotation_transport.HostedError):
                client.responses.create(model=MODEL, input=[])

    with pytest.raises(AssertionError, match=r"outside this machine: \['api.mistral.ai'\]"):
        careless()


# --- A job, start to finish --------------------------------------------------


def test_a_batch_run_records_its_job_and_what_answered(run, server) -> None:
    server.plans.append({"states": ["QUEUED", "RUNNING", "SUCCESS"]})
    assert run("--batch") == 0, run.output
    [job] = run.jobs
    [upload] = server.files.values()
    assert job == {
        "id": "job-1",
        "file_id": "file-1",
        "submitted_at": job["submitted_at"],
        "state": "SUCCESS",
        "collected": True,
        "requests": SPEECHES,
        "body_sha256": hashlib.sha256(upload).hexdigest(),
        "answered_by": {SERVED: SPEECHES},
    }
    manifest = run.manifest
    assert manifest["status"] == "complete"
    assert manifest["answered_by"] == {SERVED: SPEECHES}
    assert manifest["requests"]["sent"] == manifest["requests"]["returned"] == SPEECHES
    assert manifest["runtime"]["served_model"] == MODEL
    assert len(run.rows()) == 2 * SPEECHES
    assert server.chats == 0


def test_the_answering_models_are_counted_when_asked_directly(run, server) -> None:
    assert run() == 0, run.output
    assert run.manifest["answered_by"] == {SERVED: SPEECHES}
    assert "batch_jobs" not in run.manifest


def test_an_answer_that_names_no_model_is_counted_as_such(run, server) -> None:
    server.served_model = None
    assert run("--batch") == 0, run.output
    assert run.manifest["answered_by"] == {"unreported": SPEECHES}


# --- Never paying by accident ------------------------------------------------


def test_poll_alone_collects_the_job_and_asks_nothing(run, server) -> None:
    assert run("--batch", "--no-wait") == 0, run.output
    assert not run.rows()
    assert run("--poll") == 0, run.output
    assert (server.chats, server.count("create")) == (0, 1)
    assert run.manifest["status"] == "complete"
    assert run.manifest["mode"] == "mistral-batch"


def test_poll_with_no_job_is_refused_without_asking_anything(run, server) -> None:
    assert run("--poll") == 1
    assert "submit a batch first" in run.output
    assert server.calls == []


def test_no_wait_without_a_batch_is_refused_before_anything_is_asked(run, server) -> None:
    assert run("--no-wait") == 1
    assert "full price" in run.output
    assert server.calls == []


def test_repeating_batch_collects_the_outstanding_job_and_submits_no_other(run, server) -> None:
    server.plans.append({"states": ["RUNNING", "RUNNING", "SUCCESS"]})
    assert run("--batch", "--no-wait") == 0, run.output
    assert run("--batch", "--no-wait") == 0, run.output
    assert "submitting nothing" in run.output
    assert run.jobs[0]["state"] == "RUNNING"
    assert run("--batch") == 0, run.output
    assert (server.count("upload"), server.count("create")) == (1, 1)
    assert run.manifest["requests"]["sent"] == SPEECHES
    assert run.manifest["status"] == "complete"


def test_asking_directly_is_refused_while_a_job_is_outstanding(run, server) -> None:
    assert run("--batch", "--no-wait") == 0, run.output
    assert run() == 1
    assert "not collected yet" in run.output
    assert server.chats == 0


# --- Which job ---------------------------------------------------------------


def test_jobs_keep_their_submission_order_and_polling_takes_the_open_one(run, server) -> None:
    """The ids sort the other way round, as the committed run's two do."""
    server.job_ids.extend(["d74c-first", "7d94-retry"])
    first = "UNSC_2000_SPV.1000_spch0001"
    server.plans.append({"invalid": (first,)})
    assert run("--batch") == 0, run.output
    assert run.manifest["requests"]["complete"] == SPEECHES - 1
    server.calls.clear()
    assert run("--batch", "--retry-failures", "--no-wait") == 0, run.output
    assert ids(server, "7d94-retry") == [first]
    assert run("--poll") == 0, run.output
    assert [name for route, name in server.calls if route == "status"] == ["7d94-retry"]
    assert run.manifest["batch_ids"] == ["d74c-first", "7d94-retry"]
    assert run.manifest["status"] == "complete"
    assert run.manifest["answered_by"] == {SERVED: SPEECHES + 1}


def test_a_manifest_that_lists_only_ids_is_polled_through_all_of_them(run, server) -> None:
    """The shape written before `batch_jobs`: sorted ids, nothing about their state."""
    server.job_ids.extend(["d74c-first", "7d94-retry"])
    server.plans.append({"answered": 2})
    assert run("--batch") == 0, run.output
    assert run("--batch", "--no-wait") == 0, run.output
    old = run.manifest
    del old["batch_jobs"], old["answered_by"]
    old["batch_ids"] = sorted(old["batch_ids"])
    (run.directory / "manifest.json").write_text(json.dumps(old), encoding="utf-8")
    assert run("--batch") == 0, run.output
    assert server.count("create") == 2
    assert run.manifest["status"] == "complete"
    assert len(run.rows()) == 2 * SPEECHES
    assert all(job["collected"] for job in run.jobs)


def test_another_runs_job_is_refused(run, server) -> None:
    assert run("--batch", "--no-wait") == 0, run.output
    server.jobs["job-1"].document["metadata"] = {"run_id": "other", "prompt_sha256": "x"}
    server.jobs["foreign"] = server.jobs["job-1"]
    before = run.files()
    assert run("--poll", "foreign") == 1
    assert "not this run's" in run.output
    assert run.files() == before


@pytest.mark.parametrize("abandoned", [False, True])
def test_a_job_found_by_hand_is_adopted_by_its_id(run, server, abandoned) -> None:
    """The console shows the job whose creation was never confirmed."""
    server.faults["create"].append("drop-after")
    assert run("--batch") == 1
    if abandoned:
        assert run("--abandon-job", "file-1") == 0, run.output
    assert run("--poll", "job-1") == 0, run.output
    assert [(job["id"], job["collected"]) for job in run.jobs] == [("job-1", True)]
    assert run.manifest["requests"]["sent"] == SPEECHES
    assert run.manifest["status"] == "complete"


def test_this_runs_job_is_adopted_when_the_manifest_does_not_name_it(run, server) -> None:
    assert run("--batch", "--no-wait") == 0, run.output
    manifest = run.manifest
    del manifest["batch_jobs"], manifest["batch_ids"]
    (run.directory / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert run("--poll", "job-1") == 0, run.output
    assert run.manifest["batch_ids"] == ["job-1"]
    assert run.manifest["status"] == "complete"


# --- Losing no job -----------------------------------------------------------


@pytest.mark.parametrize("fault", ["drop-after", "cut"])
def test_a_job_created_without_an_answer_is_not_asked_for_twice(run, server, fault) -> None:
    server.faults["create"].append(fault)
    assert run("--batch") == 1
    assert "may exist and be charged for" in run.output
    assert server.count("create") == 1
    [job] = run.jobs
    assert (job["id"], job["state"], job["file_id"]) == (None, "UNCONFIRMED", "file-1")
    assert run.manifest["requests"]["sent"] == 0

    assert run("--batch") == 0, run.output
    assert (server.count("create"), server.count("upload")) == (1, 1)
    assert run.manifest["batch_ids"] == ["job-1"]
    assert run.manifest["requests"]["sent"] == SPEECHES
    assert run.manifest["status"] == "complete"


@pytest.mark.parametrize("fault", ["drop", 500, 503])
def test_a_job_that_cannot_be_found_waits_for_a_person(run, server, fault) -> None:
    server.faults["create"].append(fault)
    assert run("--batch") == 1
    assert run("--batch") == 1
    assert "--abandon-job file-1" in run.output
    assert server.count("create") == 1

    assert run("--abandon-job", "file-1") == 0, run.output
    assert run("--batch") == 0, run.output
    assert server.count("create") == 2
    assert [job["state"] for job in run.jobs] == ["ABANDONED", "SUCCESS"]
    assert run.manifest["status"] == "complete"


@pytest.mark.parametrize("status", [401, 422, 429])
def test_a_refused_job_leaves_nothing_outstanding(run, server, status) -> None:
    server.faults["create"].append(status)
    assert run("--batch") == 1
    assert "none was created" in run.output
    assert server.count("create") == 1
    assert "batch_jobs" not in run.manifest
    assert run("--batch") == 0, run.output


def test_the_id_is_on_disk_before_anything_else_happens(run, server, monkeypatch) -> None:
    """The command dies as soon as it starts to wait."""

    def interrupted(*_: object, **__: object) -> None:
        raise KeyboardInterrupt

    with monkeypatch.context() as patched:
        patched.setattr(annotation_jobs, "follow", interrupted)
        with pytest.raises(KeyboardInterrupt):
            run("--batch")
    assert run.manifest["batch_ids"] == ["job-1"]
    assert run("--batch") == 0, run.output
    assert server.count("create") == 1


@pytest.mark.slow
@pytest.mark.skipif(not hasattr(signal, "SIGKILL"), reason="needs SIGKILL")
def test_a_command_killed_while_submitting_leaves_a_job_that_is_found(run, server) -> None:
    """A real process, killed between the server creating the job and its answer."""
    create = server.do_create
    process: list[subprocess.Popen] = []

    def create_and_kill(*args):
        result = create(*args)
        process[0].kill()
        process[0].wait()
        return result

    server.do_create = create_and_kill
    environment = {**os.environ, **LOOPBACK_ENVIRONMENT, "GENOCIDE_DATA_ROOT": str(run.data)}
    process.append(
        subprocess.Popen(
            [sys.executable, str(ROOT / "scripts" / "14_llm_annotate.py"), "--run-id", "paid",
             "--model", MODEL, "--reasoning-location", "request", "--reasoning-effort", "max",
             "--temperature", "1.0", "--top-p", "1.0", "--limit", str(SPEECHES), "--smoke", "--batch"],
            env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
    )
    process[0].wait(timeout=60)
    server.do_create = create
    assert run.jobs[0]["state"] == "UNCONFIRMED"
    assert run("--batch") == 0, run.output
    assert server.count("create") == 1
    assert run.manifest["status"] == "complete"


# --- Losing no answer --------------------------------------------------------


@pytest.mark.parametrize("ending", ["FAILED", "CANCELLED", "TIMEOUT_EXCEEDED", "EXPIRED"])
def test_a_job_that_ends_early_is_collected_and_then_reported(run, server, ending) -> None:
    server.plans.append({"states": ["RUNNING", ending], "answered": 3})
    assert run("--batch") == 1
    assert f"job-1 ended with status {ending}" in run.output
    assert len(run.rows()) == 6
    assert (run.jobs[0]["state"], run.jobs[0]["collected"]) == (ending, True)

    assert run("--batch") == 0, run.output
    assert len(ids(server, "job-2")) == SPEECHES - 3
    assert run.manifest["status"] == "complete"
    assert run.manifest["usage"]["output_tokens"] == SPEECHES * 1050


def test_a_job_that_ends_with_no_answer_at_all_can_be_replaced(run, server) -> None:
    server.plans.append({"states": ["FAILED"], "answered": 0})
    assert run("--batch") == 1
    assert "why it failed" in run.output
    assert run.jobs[0]["collected"] is True
    assert run("--batch") == 0, run.output


def test_collecting_twice_changes_nothing(run, server) -> None:
    refused, invalid = "UNSC_2000_SPV.1000_spch0000", "UNSC_2000_SPV.1000_spch0002"
    server.plans.append({"refused": (refused,), "invalid": (invalid,)})
    assert run("--batch") == 0, run.output
    assert {row["custom_id"]: (row["kind"], row["batch"]) for row in run.rows("failures")} == {
        refused: ("transport_refusal", "job-1"),
        invalid: ("validation_failure", "job-1"),
    }
    before = run.files()
    assert run("--poll", "job-1") == 0, run.output
    assert server.count("download") == 4
    assert run.files() == before
    assert run("--poll") == 0, run.output
    assert "already collected" in run.output
    assert run.files() == before


def test_an_interrupted_collection_is_finished_by_the_next(run, server, monkeypatch) -> None:
    invalid = "UNSC_2000_SPV.1000_spch0000"
    server.plans.append({"invalid": (invalid,)})
    assert run("--batch", "--no-wait") == 0, run.output
    record = importlib.import_module("lib.annotation_runtime").RunRecord
    checkpoint, written = record.checkpoint, []

    def dies_after_two(self, *args, **kwargs):
        checkpoint(self, *args, **kwargs)
        written.append(1)
        if len(written) == 2:
            raise KeyboardInterrupt

    with monkeypatch.context() as patched:
        patched.setattr(record, "checkpoint", dies_after_two)
        with pytest.raises(KeyboardInterrupt):
            run("--poll")
    assert run.jobs[0]["collected"] is False
    assert run("--poll") == 0, run.output
    manifest = run.manifest
    assert len(run.rows()) == 2 * (SPEECHES - 1)
    assert [row["custom_id"] for row in run.rows("failures")] == [invalid]
    assert manifest["requests"]["returned"] == SPEECHES
    assert manifest["answered_by"] == run.jobs[0]["answered_by"] == {SERVED: SPEECHES}
    assert manifest["usage"]["output_tokens"] == SPEECHES * 1050


def test_answers_the_server_does_not_hand_over_keep_the_job_open(run, server) -> None:
    status = server.do_status

    def without_file(*args):
        code, body = status(*args)
        return code, json.dumps({**json.loads(body), "output_file": None}).encode()

    server.do_status = without_file
    assert run("--batch") == 1
    assert "names no file" in run.output
    assert run.jobs[0]["collected"] is False
    server.do_status = status
    assert run("--batch") == 0, run.output
    assert server.count("create") == 1


def test_a_status_nobody_declared_is_not_taken_for_an_ending(run, server) -> None:
    server.plans.append({"states": ["VALIDATING", "SUCCESS"]})
    assert run("--batch") == 1
    assert "VALIDATING" in run.output
    assert run.jobs[0]["collected"] is False
    assert run("--batch") == 0, run.output
    assert server.count("create") == 1


def test_a_job_the_server_has_lost_can_be_given_up(run, server) -> None:
    assert run("--batch", "--no-wait") == 0, run.output
    server.jobs.clear()
    assert run("--batch") == 1
    assert "--abandon-job job-1" in run.output
    assert run("--abandon-job", "nonsense") == 1
    assert run("--abandon-job", "job-1") == 0, run.output
    assert run("--batch") == 0, run.output
    assert run.manifest["status"] == "complete"


def test_unusual_line_separators_in_an_answer_do_not_break_its_line() -> None:
    row = {"custom_id": "s", "text": "one\u2028two\u0085three"}
    payload = (json.dumps(row, ensure_ascii=False) + "\n").encode()
    assert annotation_transport._json_lines(payload) == [row]


# --- A server that is busy ---------------------------------------------------


@pytest.mark.parametrize("route", ["upload", "status", "download"])
@pytest.mark.parametrize("fault", [429, 500, 503, "drop", "cut"])
def test_a_passing_fault_is_waited_out(run, server, slept, route, fault) -> None:
    server.faults[route].extend([fault, fault])
    assert run("--batch") == 0, run.output
    assert slept == [1.0, 2.0]
    assert server.count("create") == 1
    assert len(run.rows()) == 2 * SPEECHES


def test_retries_are_bounded_and_the_job_survives_them(run, server, slept) -> None:
    server.faults["status"].extend([503] * annotation_transport.ATTEMPTS)
    assert run("--batch") == 1
    assert "collect it with --batch --poll" in run.output
    assert server.count("status") == annotation_transport.ATTEMPTS
    assert slept == list(annotation_transport.BACKOFF_SECONDS)
    assert run("--poll") == 0, run.output
    assert server.count("create") == 1


def test_an_upload_that_never_succeeds_creates_no_job(run, server) -> None:
    server.faults["upload"].extend([503] * annotation_transport.ATTEMPTS)
    assert run("--batch") == 1
    assert "no job was created" in run.output
    assert server.count("create") == 0
    assert run("--batch") == 0, run.output


def test_a_refusal_is_not_retried(run, server, slept) -> None:
    server.faults["status"].append(403)
    assert run("--batch") == 1
    assert server.count("status") == 1
    assert slept == []


def test_retry_after_is_honoured_in_both_its_forms(run, server, slept) -> None:
    later = datetime.now(UTC) + timedelta(seconds=300)
    server.faults["status"].extend(
        [
            (429, {"Retry-After": "7"}),
            (503, {"Retry-After": format_datetime(later, usegmt=True)}),
            (503, {"Retry-After": "0"}),
            (503, {"Retry-After": "soon"}),
        ]
    )
    assert run("--batch") == 0, run.output
    assert slept[0] == 7.0
    assert 200 < slept[1] <= 300
    assert slept[2:] == [4.0, 8.0]


def test_a_very_long_retry_after_ends_the_command_instead(run, server, slept) -> None:
    server.faults["status"].append((429, {"Retry-After": "86400"}))
    assert run("--batch") == 1
    assert slept == []
    assert server.count("status") == 1
    assert run.jobs[0]["collected"] is False


# --- The key ------------------------------------------------------------------


def test_the_key_is_sent_and_never_written_or_printed(run, server) -> None:
    server.faults["chat"].append(401)
    refusal = server.send

    def echoing(request, status, payload, headers, cut=False):
        if status == 401:
            payload = json.dumps({"message": f"bad key {KEY}"}).encode()
        refusal(request, status, payload, headers, cut=cut)

    server.send = echoing
    assert run() == 0, run.output
    printed = run.output
    assert run("--batch", "--retry-failures") == 0, run.output
    assert server.keys == {f"Bearer {KEY}"}
    assert KEY not in printed + run.output
    assert run.rows("failures")[0]["reason"].endswith('{"message": "bad key [key]"}')
    written = [path for path in run.data.rglob("*") if path.is_file()]
    assert written
    assert not [path for path in written if KEY.encode() in path.read_bytes()]


@pytest.mark.parametrize(
    "url,refused",
    [
        ("https://api.mistral.ai", False),
        ("https://api.mistral.ai/v1", False),
        ("http://127.0.0.1:8000", False),
        ("http://localhost:8000", False),
        ("http://[::1]:8000", False),
        ("http://api.mistral.ai", True),
        ("HTTP://api.mistral.ai", True),
        ("http://127.0.0.1.example.org", True),
        ("http://localhost.example.org", True),
        ("https://user:secret@api.mistral.ai", True),
        ("ftp://api.mistral.ai", True),
        ("api.mistral.ai", True),
        ("http://[broken", True),
    ],
)
def test_a_key_goes_only_over_https_or_to_this_machine(url, refused, monkeypatch) -> None:
    assert bool(annotation_transport.hosted_url_problem(url)) is refused
    for name in ("VLLM_BASE_URL", "OLLAMA_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("MISTRAL_BASE_URL", url)
    monkeypatch.setenv("MISTRAL_API_KEY", KEY)
    if refused:
        with pytest.raises(SystemExit):
            annotation_transport.client()
    else:
        annotation_transport.client()


def test_a_key_http_would_quote_back_is_refused_unprinted(monkeypatch, capsys) -> None:
    for name in ("VLLM_BASE_URL", "OLLAMA_BASE_URL"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("MISTRAL_BASE_URL", "https://api.mistral.ai")
    monkeypatch.setenv("MISTRAL_API_KEY", "abc\r\ndef")
    with pytest.raises(SystemExit):
        annotation_transport.client()
    assert "abc" not in "".join(capsys.readouterr())


# --- Records already written --------------------------------------------------


def test_every_committed_run_still_loads() -> None:
    for directory in sorted(model_runs.RUNS.iterdir()):
        manifest = annotate.read_manifest(directory / "manifest.json")
        model_runs.validate(manifest, model_runs.read_rows(directory / "annotations.jsonl"))
        jobs = annotate.recorded_jobs(manifest)
        assert [job["id"] for job in jobs] == manifest["batch_ids"]
        assert "answered_by" not in manifest


# --- The command a person types ----------------------------------------------


@pytest.mark.slow
def test_the_runner_probes_submits_and_collects(server, tmp_path) -> None:
    corpus(tmp_path)
    environment = {
        **{name: value for name, value in os.environ.items() if not name.endswith("_BASE_URL")},
        **LOOPBACK_ENVIRONMENT,
        "GENOCIDE_DATA_ROOT": str(tmp_path),
        "GENOCIDE_NOTES_ROOT": str(tmp_path / "notes"),
        "GENOCIDE_WEB_DATA_ROOT": str(tmp_path / "web"),
        "GENOCIDE_EXPECTED_SPEECHES": str(SPEECHES + 1),
        "MISTRAL_API_KEY": KEY,
    }

    def runner(*flags: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "run_mistral_annotate.py"), "--base-url",
             server.url, "--run-id", "paid", "--limit", str(SPEECHES), "--smoke",
             "--probe-speeches", "1", "--probe-spares", "0", "--poll-interval", "0.1", *flags],
            env=environment, capture_output=True, text=True, encoding="utf-8", timeout=120,
        )

    submitted = runner("--batch", "--no-wait")
    assert submitted.returncode == 0, submitted.stdout + submitted.stderr
    asked = server.chats
    assert asked == 3  # the probe's three levels
    collected = runner("--poll")
    assert collected.returncode == 0, collected.stdout + collected.stderr
    assert (server.chats, server.count("create")) == (asked, 1)
    assert KEY not in submitted.stdout + submitted.stderr + collected.stdout + collected.stderr
    manifest = json.loads(
        (tmp_path / "interim/model_annotation_smoke/paid/manifest.json").read_text(encoding="utf-8")
    )
    assert manifest["status"] == "complete"
