"""Offline tests for the Mistral 5 API (sync + Batch) backend and run_mistral_annotate.py."""

from __future__ import annotations

import importlib.util
import io
import json
import sys
import types
from pathlib import Path

import pytest
from lib import annotation_runner, annotation_runtime, annotation_transport, llm

pytestmark = pytest.mark.usefixtures("loopback_only")

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, rel_path: str):
    path = ROOT / rel_path
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


run_mistral = _load("unsc_run_mistral_annotate", "scripts/run_mistral_annotate.py")


def test_mistral_chat_body_translation_omits_temperature_and_validates_effort() -> None:
    req = llm.SpeechRequest(
        filename="s.txt", custom_id="s", system="sys", user="usr", ordinals=(1,)
    )
    resp_body = llm.request_body(
        req,
        model="mistral-5-0-flash",
        reasoning_effort="high",
        reasoning_location="request",
        max_output_tokens=4096,
        temperature=1.0,
        top_p=1.0,
    )
    chat = annotation_transport.mistral_chat_body(resp_body)
    assert chat["model"] == "mistral-5-0-flash"
    assert chat["messages"] == [
        {"role": "system", "content": "sys"},
        {"role": "user", "content": "usr"},
    ]
    assert chat["reasoning_effort"] == "high"
    assert chat["max_tokens"] == 4096
    assert "temperature" not in chat
    assert chat["response_format"]["type"] == "json_schema"
    assert chat["response_format"]["json_schema"]["strict"] is True

    bad = dict(resp_body, reasoning={"effort": "medium"})
    with pytest.raises(ValueError, match="low, high, max"):
        annotation_transport.mistral_chat_body(bad)


def test_mistral_to_responses_maps_thinking_text_usage_and_truncation() -> None:
    chat_reply = {
        "id": "cmpl_1",
        "model": "mistral-5-0-flash",
        "choices": [
            {
                "finish_reason": "stop",
                "message": {
                    "role": "assistant",
                    "content": [
                        {"type": "thinking", "thinking": [{"type": "text", "text": "chain"}]},
                        {"type": "text", "text": '{"occurrences": []}'},
                    ],
                },
            }
        ],
        "usage": {
            "prompt_tokens": 120,
            "completion_tokens": 55,
            "prompt_tokens_details": {"cached_tokens": 80},
            "completion_tokens_details": {"reasoning_tokens": 30},
        },
    }
    converted = annotation_transport.mistral_to_responses(chat_reply)
    assert annotation_transport.output_text(converted) == '{"occurrences": []}'
    assert annotation_transport.reasoning_chars(converted) == len("chain")
    assert annotation_transport.usage_of(converted) == {
        "input_tokens": 120,
        "output_tokens": 55,
        "reasoning_tokens": 30,
        "cached_tokens": 80,
    }

    truncated = annotation_transport.mistral_to_responses(
        {
            **chat_reply,
            "choices": [{"finish_reason": "length", "message": {"role": "assistant", "content": "{"}}],
        }
    )
    with pytest.raises(annotation_transport.ResponseTruncated):
        annotation_transport.output_text(truncated)


def test_mistral_client_sync_and_batch_http_calls(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, str]] = []

    def fake_urlopen(req, timeout=None):
        seen.append((req.get_method(), req.full_url))
        if req.full_url.endswith("/v1/chat/completions"):
            payload = {
                "id": "c1",
                "model": "mistral-5-0-flash",
                "choices": [
                    {"finish_reason": "stop", "message": {"role": "assistant", "content": "{}"}}
                ],
                "usage": {
                    "prompt_tokens": 10,
                    "completion_tokens": 5,
                    "completion_tokens_details": {"reasoning_tokens": 2},
                },
            }
            return io.BytesIO(json.dumps(payload).encode("utf-8"))
        if req.full_url.endswith("/v1/files"):
            return io.BytesIO(json.dumps({"id": "file_abc"}).encode("utf-8"))
        if req.full_url.endswith("/v1/batch/jobs"):
            return io.BytesIO(json.dumps({"id": "job_xyz", "status": "QUEUED"}).encode("utf-8"))
        if req.full_url.endswith("/v1/batch/jobs/job_xyz"):
            return io.BytesIO(
                json.dumps({"id": "job_xyz", "status": "SUCCESS", "output_file": "file_out"}).encode(
                    "utf-8"
                )
            )
        if req.full_url.endswith("/v1/files/file_out/content"):
            line = json.dumps({"custom_id": "s1", "response": {"status_code": 200, "body": {}}})
            return io.BytesIO((line + "\n").encode("utf-8"))
        raise AssertionError(req.full_url)

    monkeypatch.delenv("VLLM_BASE_URL", raising=False)
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    monkeypatch.setenv("MISTRAL_BASE_URL", "https://api.mistral.ai")
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    monkeypatch.setattr(annotation_transport.urllib.request, "urlopen", fake_urlopen)

    api = annotation_transport.client(timeout=30)
    res = api.responses.create(
        model="mistral-5-0-flash",
        input=[{"role": "user", "content": "hi"}],
        reasoning={"effort": "low"},
    )
    assert annotation_transport.output_text(res.model_dump(mode="json")) == "{}"

    fid = api.responses.upload_batch_file(
        annotation_transport.batch_payload(
            [{"custom_id": "s1", "body": {"model": "mistral-5-0-flash"}}]
        )
    )
    assert fid == "file_abc"
    job = api.responses.create_batch_job(fid, model="mistral-5-0-flash")
    assert job["id"] == "job_xyz"
    assert api.responses.get_batch_job("job_xyz")["status"] == "SUCCESS"
    assert api.responses.download_file_jsonl("file_out")[0]["custom_id"] == "s1"
    assert seen == [
        ("POST", "https://api.mistral.ai/v1/chat/completions"),
        ("POST", "https://api.mistral.ai/v1/files"),
        ("POST", "https://api.mistral.ai/v1/batch/jobs"),
        ("GET", "https://api.mistral.ai/v1/batch/jobs/job_xyz"),
        ("GET", "https://api.mistral.ai/v1/files/file_out/content"),
    ]


def test_mistral_runtime_record_requires_temperature_one(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VLLM_BASE_URL", raising=False)
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    monkeypatch.setenv("MISTRAL_BASE_URL", "https://api.mistral.ai")
    args = types.SimpleNamespace(
        model="mistral-5-0-flash",
        reasoning_effort="high",
        reasoning_location="request",
        temperature=1.0,
        top_p=1.0,
    )
    rec = annotation_runtime.runtime_record(args)
    assert rec["route"] == "mistral-chat-completions"
    assert rec["served_model"] == "mistral-5-0-flash"
    assert rec["environments"] == {"annotator": "locked", "server": "mistral-api"}

    bad_temp = types.SimpleNamespace(**{**vars(args), "temperature": 0.0})
    with pytest.raises(SystemExit):
        annotation_runtime.runtime_record(bad_temp)


def test_run_mistral_dry_run_and_strips_other_backends(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    code = run_mistral.main(
        [
            "--profile",
            "mistral5-flash",
            "--run-id",
            "2026-12-18-mistral5-smoke",
            "--limit",
            "3",
            "--smoke",
            "--batch",
            "--dry-run",
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "probe_reasoning.py" in out and "--levels low,high,max" in out
    assert "14_llm_annotate.py" in out and "--batch" in out and "--temperature 1.0" in out

    launched: list[tuple[list[str], dict[str, str]]] = []
    monkeypatch.setenv("VLLM_BASE_URL", "http://bad/v1")
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://bad2/v1")
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    monkeypatch.setattr(run_mistral, "check_corpus", lambda _: None)
    monkeypatch.setattr(
        annotation_runner.subprocess,
        "call",
        lambda cmd, cwd=None, env=None: launched.append((cmd, env)) or 0,
    )
    rc = run_mistral.main(
        [
            "--profile",
            "mistral5-flash",
            "--run-id",
            "2026-12-18-mistral5-smoke",
            "--limit",
            "3",
            "--smoke",
            "--batch",
        ]
    )
    assert rc == 0
    assert len(launched) == 2
    assert "VLLM_BASE_URL" not in launched[0][1]
    assert "OLLAMA_BASE_URL" not in launched[0][1]
    assert launched[0][1]["MISTRAL_BASE_URL"] == "https://api.mistral.ai"


@pytest.mark.parametrize(
    "text,key",
    [
        ("MISTRAL_API_KEY=abc", "abc"),
        ("export MISTRAL_API_KEY=abc", "abc"),
        ('MISTRAL_API_KEY="abc"', "abc"),
        ("MISTRAL_API_KEY='abc' # mine", "abc"),
        ("MISTRAL_API_KEY=abc # mine", "abc"),
        ("MISTRAL_API_KEY=ab#c", "ab#c"),
        ('MISTRAL_API_KEY="ab #c"', "ab #c"),
        ("OTHER=x\r\nMISTRAL_API_KEY=abc\r\nMORE=y\r\n", "abc"),
        ("\ufeffMISTRAL_API_KEY=abc", "abc"),
        ("MISTRAL_API_KEY=old\nMISTRAL_API_KEY=abc", "abc"),
        ("# MISTRAL_API_KEY=abc", None),
        ("MISTRAL_API_KEY=", None),
        ("MISTRAL_API_KEY= # to fill in", None),
        ("MISTRAL_API_KEY_OLD=abc", None),
    ],
)
def test_the_key_is_read_from_dotenv_as_a_shell_reads_it(tmp_path, text, key) -> None:
    path = tmp_path / ".env"
    path.write_bytes(text.encode("utf-8"))
    assert run_mistral.load_dotenv_key(path, "MISTRAL_API_KEY") == key


@pytest.mark.parametrize(
    "flags,reason",
    [
        (["--no-wait"], "--no-wait needs --batch or --poll"),
        (["--base-url", "http://api.mistral.ai"], "https"),
    ],
)
def test_the_runner_refuses_before_the_paid_probe(monkeypatch, capsys, flags, reason) -> None:
    launched: list[object] = []
    monkeypatch.setattr(annotation_runner.subprocess, "call", lambda *a, **k: launched.append(a))
    with pytest.raises(SystemExit):
        run_mistral.main(["--run-id", "x", *flags])
    assert reason in capsys.readouterr().err
    assert not launched


@pytest.mark.parametrize("flags", [["--poll"], ["--abandon-job", "job-1"]])
def test_neither_collecting_nor_abandoning_runs_the_probe(monkeypatch, flags) -> None:
    launched: list[list[str]] = []
    monkeypatch.setenv("MISTRAL_API_KEY", "test-key")
    monkeypatch.setattr(run_mistral, "check_corpus", lambda _: None)
    monkeypatch.setattr(
        annotation_runner.subprocess, "call", lambda command, **_: launched.append(command) or 0
    )
    assert run_mistral.main(["--run-id", "x", *flags]) == 0
    [command] = launched
    assert command[1].endswith("14_llm_annotate.py")
    assert command[-len(flags) :] == flags
