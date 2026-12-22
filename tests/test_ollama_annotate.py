"""Offline tests for the Ollama annotation backend and scripts/run_mac_annotate.py."""

from __future__ import annotations

import importlib.util
import io
import json
import sys
import types
from pathlib import Path

import pytest
from lib import annotation_runner, annotation_runtime, annotation_transport, probes

ROOT = Path(__file__).resolve().parents[1]


def _load(name: str, rel_path: str):
    path = ROOT / rel_path
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


run_mac = _load("unsc_run_mac_annotate", "scripts/run_mac_annotate.py")

DIGEST = "a" * 64


def test_backend_selection_requires_exactly_one_route(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VLLM_BASE_URL", raising=False)
    monkeypatch.delenv("OLLAMA_BASE_URL", raising=False)
    with pytest.raises(SystemExit):
        annotation_transport.backend_name()

    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11435/v1")
    assert annotation_transport.backend_name() == "ollama"

    monkeypatch.setenv("VLLM_BASE_URL", "http://127.0.0.1:8000/v1")
    with pytest.raises(SystemExit):
        annotation_transport.backend_name()

    monkeypatch.delenv("OLLAMA_BASE_URL")
    assert annotation_transport.backend_name() == "vllm"


def test_ollama_client_posts_responses_without_openai_sdk(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: list[tuple[str, dict[str, object]]] = []

    def fake_urlopen(req, timeout=None):
        seen.append((req.full_url, json.loads(req.data.decode("utf-8"))))
        body = json.dumps({"status": "completed", "output": []}).encode("utf-8")
        return io.BytesIO(body)

    monkeypatch.delenv("VLLM_BASE_URL", raising=False)
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11435/v1")
    monkeypatch.setattr(annotation_transport.urllib.request, "urlopen", fake_urlopen)

    api = annotation_transport.client(timeout=42)
    result = api.responses.create(
        model="qwen4:35b-a3b",
        input=[{"role": "user", "content": "hi"}],
        reasoning={"effort": "xhigh"},
    )
    assert result.model_dump(mode="json") == {"status": "completed", "output": []}
    # Gemma's boolean thinking translates to effort none/high on Ollama /v1/responses.
    api.responses.create(
        model="gemma4:31b",
        input=[{"role": "user", "content": "hi"}],
        extra_body={"chat_template_kwargs": {"enable_thinking": False}},
    )
    api.responses.create(
        model="gemma4:31b",
        input=[{"role": "user", "content": "hi"}],
        extra_body={"chat_template_kwargs": {"enable_thinking": True}},
    )
    assert seen == [
        (
            "http://localhost:11435/v1/responses",
            {
                "model": "qwen4:35b-a3b",
                "input": [{"role": "user", "content": "hi"}],
                "reasoning": {"effort": "xhigh"},
            },
        ),
        (
            "http://localhost:11435/v1/responses",
            {
                "model": "gemma4:31b",
                "input": [{"role": "user", "content": "hi"}],
                "reasoning": {"effort": "none"},
            },
        ),
        (
            "http://localhost:11435/v1/responses",
            {
                "model": "gemma4:31b",
                "input": [{"role": "user", "content": "hi"}],
                "reasoning": {"effort": "high"},
            },
        ),
    ]


def test_reasoning_chars_counts_summary_text_and_ladder_uses_it() -> None:
    body = {
        "output": [
            {"type": "reasoning", "summary": [{"type": "summary_text", "text": "step one; step two"}]},
            {"type": "message", "content": [{"type": "output_text", "text": "{}"}]},
        ]
    }
    assert annotation_transport.reasoning_chars(body) == len("step one; step two")

    climbing = probes.assess_ladder(
        [
            {"level": "low", "reasoning_tokens": 0, "reasoning_chars": 200, "latency_seconds": 1.0},
            {"level": "low", "reasoning_tokens": 0, "reasoning_chars": 250, "latency_seconds": 1.2},
            {"level": "xhigh", "reasoning_tokens": 0, "reasoning_chars": 3000, "latency_seconds": 5.0},
            {"level": "xhigh", "reasoning_tokens": 0, "reasoning_chars": 3200, "latency_seconds": 5.5},
        ],
        ["low", "xhigh"],
    )
    assert climbing["passed"] is True
    assert climbing["metric"] == "reasoning_chars"
    assert [lvl["median_reasoning_chars"] for lvl in climbing["levels"]] == [225.0, 3100.0]

    flat = probes.assess_ladder(
        [
            {"level": "low", "reasoning_tokens": 0, "reasoning_chars": 500, "latency_seconds": 1.0},
            {"level": "xhigh", "reasoning_tokens": 0, "reasoning_chars": 500, "latency_seconds": 1.0},
        ],
        ["low", "xhigh"],
    )
    assert flat["passed"] is False


def test_ollama_runtime_record_requires_full_digest(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("VLLM_BASE_URL", raising=False)
    monkeypatch.setenv("OLLAMA_BASE_URL", "http://localhost:11435/v1")
    monkeypatch.setenv("OLLAMA_MODEL_DIGEST", f"sha256:{DIGEST}")
    monkeypatch.setenv("OLLAMA_VERSION", "0.40.23")
    monkeypatch.setenv("OLLAMA_RUNNER", "mlx")
    monkeypatch.setenv("OLLAMA_QUANTIZATION", "nvfp4")
    monkeypatch.setenv("OLLAMA_CONTEXT_LENGTH", "262144")
    monkeypatch.setenv("OLLAMA_HARDWARE", "Apple Silicon")

    args = types.SimpleNamespace(
        model="qwen4:35b-a3b",
        reasoning_effort="xhigh",
        reasoning_location="request",
        temperature=0.0,
        top_p=1.0,
    )
    record = annotation_runtime.runtime_record(args)
    assert record["route"] == "ollama-responses"
    assert record["model_digest"] == DIGEST
    assert record["ollama_version"] == "0.40.23"
    assert record["runner"] == "mlx"
    assert record["quantization"] == "nvfp4"
    assert record["serving"]["context_length"] == 262144
    assert record["environments"] == {"annotator": "locked", "server": "ollama"}

    monkeypatch.setenv("OLLAMA_MODEL_DIGEST", "short")
    with pytest.raises(SystemExit):
        annotation_runtime.runtime_record(args)


def test_run_mac_profiles_dry_run_and_inspect_runtime(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert run_mac.default_endpoint(local=False, platform="darwin") == "http://localhost:11434"
    assert run_mac.default_endpoint(local=False, platform="win32") == "http://localhost:11435"
    assert run_mac.base_url_v1("http://localhost:11435/") == "http://localhost:11435/v1"

    code = run_mac.main(
        [
            "--profile",
            "qwen4",
            "--run-id",
            "2026-12-17-qwen4-smoke",
            "--limit",
            "3",
            "--smoke",
            "--dry-run",
        ]
    )
    assert code == 0
    out = capsys.readouterr().out
    assert "probe_reasoning.py" in out and "--levels low,high,xhigh" in out
    assert "14_llm_annotate.py" in out and "--reasoning-effort xhigh" in out

    def fake_api(endpoint, path, payload=None, *, timeout=30.0):
        if path == "/api/generate":
            return {"done": True}
        if path == "/api/ps":
            return {
                "models": [
                    {
                        "name": "qwen4:35b-a3b",
                        "digest": DIGEST,
                        "context_length": 262144,
                        "runner": "mlx",
                    }
                ]
            }
        if path == "/api/show":
            return {"details": {"quantization_level": "nvfp4", "runner": "mlx"}}
        raise AssertionError(path)

    monkeypatch.setattr(run_mac, "_api_call", fake_api)
    env = run_mac.inspect_runtime("http://localhost:11435", "qwen4:35b-a3b", "0.40.23")
    assert env == {
        "OLLAMA_BASE_URL": "http://localhost:11435/v1",
        "OLLAMA_MODEL_DIGEST": DIGEST,
        "OLLAMA_VERSION": "0.40.23",
        "OLLAMA_RUNNER": "mlx",
        "OLLAMA_QUANTIZATION": "nvfp4",
        "OLLAMA_CONTEXT_LENGTH": "262144",
    }


def test_run_mac_runs_probe_then_annotate_strips_vllm_and_unloads(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    launched: list[tuple[list[str], dict[str, str]]] = []
    unloaded: list[str] = []

    monkeypatch.setenv("VLLM_BASE_URL", "http://should-be-stripped/v1")
    monkeypatch.setattr(run_mac, "check_corpus", lambda _: None)
    monkeypatch.setattr(run_mac, "probe_version", lambda endpoint, timeout=3.0: "0.40.23")
    monkeypatch.setattr(
        run_mac,
        "installed_models",
        lambda endpoint: [{"name": "qwen4:35b-a3b", "size": 36_000_000_000}],
    )
    monkeypatch.setattr(
        run_mac,
        "inspect_runtime",
        lambda endpoint, model, version: {
            "OLLAMA_BASE_URL": "http://localhost:11435/v1",
            "OLLAMA_MODEL_DIGEST": DIGEST,
            "OLLAMA_VERSION": version,
            "OLLAMA_RUNNER": "mlx",
            "OLLAMA_QUANTIZATION": "nvfp4",
            "OLLAMA_CONTEXT_LENGTH": "262144",
        },
    )
    monkeypatch.setattr(
        annotation_runner.subprocess,
        "call",
        lambda cmd, cwd=None, env=None: launched.append((cmd, env)) or 0,
    )
    monkeypatch.setattr(
        run_mac,
        "unload_model",
        lambda endpoint, model: unloaded.append(model) or True,
    )

    code = run_mac.main(
        [
            "--profile",
            "qwen4",
            "--run-id",
            "2026-12-17-qwen4-mac-smoke",
            "--limit",
            "3",
            "--smoke",
            "--endpoint",
            "http://localhost:11435",
        ]
    )
    assert code == 0
    assert len(launched) == 2
    assert "probe_reasoning.py" in launched[0][0][1]
    assert "14_llm_annotate.py" in launched[1][0][1]
    assert "VLLM_BASE_URL" not in launched[0][1]
    assert launched[0][1]["OLLAMA_BASE_URL"] == "http://localhost:11435/v1"
    assert launched[0][1]["OLLAMA_MODEL_DIGEST"] == DIGEST
    assert unloaded == ["qwen4:35b-a3b"]


def test_probe_skips_single_speech_validation_error_using_spare(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    probe_mod = _load("ollama_probe_spare_test", "scripts/probe_reasoning.py")
    referents = tmp_path / "referents.csv"
    referents.write_text("list", encoding="utf-8")
    pack = types.SimpleNamespace(sha256="prompt", constraints=frozenset())
    pool = [
        types.SimpleNamespace(
            meta={}, body=name, custom_id=name, occurrences=[types.SimpleNamespace(occurrence_id=name, ordinal=1)]
        )
        for name in ("bad_first", "good_second", "good_third")
    ]

    class Truncated(ValueError):
        pass

    api = types.SimpleNamespace(
        responses=types.SimpleNamespace(
            create=lambda **body: types.SimpleNamespace(model_dump=lambda **_: body)
        )
    )
    fake_step = types.SimpleNamespace(
        client=lambda: api,
        runtime_record=lambda _: {"route": "ollama-responses"},
        ResponseTruncated=Truncated,
        output_text=lambda body: body["body"],
        reasoning_chars=lambda body: 200 if body["level"] == "low" else 2000,
        usage_of=lambda _: {"reasoning_tokens": 0, "output_tokens": 50},
    )

    def validate(text, **_):
        if text == "bad_first":
            raise ValueError("Unknown referent: genocide in general")

    monkeypatch.setattr(probe_mod, "PROBES", tmp_path / "probes")
    monkeypatch.setattr(probe_mod, "REFERENTS", referents)
    monkeypatch.setattr(probe_mod, "annotation_transport", fake_step)
    monkeypatch.setattr(probe_mod, "annotation_runtime", fake_step)
    monkeypatch.setattr(probe_mod.annotate, "gather", lambda limit: (pool, pool[:limit], 8))
    monkeypatch.setattr(probe_mod.audit, "read_referent_list", lambda _: types.SimpleNamespace(current={"general"}))
    monkeypatch.setattr(probe_mod.llm, "read_referent_table", lambda _: [])
    monkeypatch.setattr(probe_mod.llm, "render_referents", lambda _: "table")
    monkeypatch.setattr(probe_mod.prompts, "load_prompt", lambda _: pack)
    monkeypatch.setattr(probe_mod.llm, "build_request", lambda meta, body, *rest, **kw: body)
    monkeypatch.setattr(
        probe_mod.llm,
        "request_body",
        lambda body, **kw: {"body": body, "level": kw["reasoning_effort"]},
    )
    monkeypatch.setattr(probe_mod.llm, "validate_response", validate)

    args = types.SimpleNamespace(
        run_id="fixture",
        model="qwen4:35b-a3b",
        model_revision=DIGEST,
        reasoning_location="request",
        levels="low,xhigh",
        speeches=2,
        spares=1,
        temperature=0.0,
        top_p=1.0,
    )
    probe_mod.run(args)
    written = json.loads((tmp_path / "probes" / "fixture" / "probe.json").read_text(encoding="utf-8"))
    assert written["passed"] is True
    assert written["metric"] == "reasoning_chars"
    assert written["speeches"] == ["good_second", "good_third"]
    assert written["skipped"][0]["custom_id"] == "bad_first"
    assert "Unknown referent" in written["skipped"][0]["reason"]
