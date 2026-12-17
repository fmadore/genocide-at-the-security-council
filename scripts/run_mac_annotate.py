#!/usr/bin/env python3
"""Run step 14 (genocide annotation) against Ollama on a local or SSH-tunnelled Mac.

Alternative to the Festus Slurm/vLLM harness (`scripts/cluster/submit_annotate.sh`):
runs the same corpus preflight, reasoning-ladder probe (`scripts/probe_reasoning.py`),
and durable checkpointing annotator (`scripts/14_llm_annotate.py`) through Ollama's
`/v1/responses` endpoint using only the repository's byte-locked Python environment
(no `openai` SDK overlay, no vLLM venv).

Works in two places:

- **Directly on the Mac** (macOS, or `--local`): talks to `http://localhost:11434`.
- **From another machine** (Windows/Linux, with an SSH alias in `~/.ssh/config`
  forwarding `LocalForward 11435 127.0.0.1:11434`, named by `--ssh-host` or
  `UNSC_OLLAMA_SSH`): reuses an already open tunnel at `http://localhost:11435`, or
  opens `ssh -N <alias>` for the run and closes it cleanly on exit.

Examples:

    # List models currently pulled on the Mac:
    python scripts/run_mac_annotate.py --list-models

    # Dry run (prints the probe and annotation commands without touching Ollama):
    python scripts/run_mac_annotate.py --profile qwen4 --run-id 2026-12-17-qwen4-mac-smoke \\
        --limit 3 --smoke --dry-run

    # Bounded smoke test (writes only under data/interim/):
    python scripts/run_mac_annotate.py --profile qwen4 --run-id 2026-12-17-qwen4-mac-smoke \\
        --limit 3 --smoke

    # Full run (resumable with the identical command):
    python scripts/run_mac_annotate.py --profile qwen4 --run-id 2026-12-17-qwen4-mac

    # Or with Gemma 4 31B:
    python scripts/run_mac_annotate.py --profile gemma --run-id 2026-12-17-gemma4-mac-smoke \\
        --limit 3 --smoke

The run manifest records the model's full 64-character SHA-256 weight digest, Ollama
version, runner (`mlx` / `gguf`), quantisation, context length, reasoning settings,
and sampling parameters. After the pass finishes or is interrupted, the model is
unloaded (`keep_alive: 0`) so the shared Mac's unified memory is freed.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shlex
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from lib.paths import SPEECHES_NORM  # noqa: E402
from preflight_annotation import check_corpus  # noqa: E402

LOCAL_ENDPOINT = "http://localhost:11434"
TUNNEL_ENDPOINT = "http://localhost:11435"
DEFAULT_SSH_HOST = "ollama-mac"
DEFAULT_MIN_CTX = 65_536
TUNNEL_WAIT_SECONDS = 15.0


@dataclass(frozen=True)
class Profile:
    """Named Ollama instrument profile mirroring `scripts/cluster/env.sh`."""

    model: str
    reasoning_effort: str
    reasoning_levels: str
    reasoning_location: str = "request"
    temperature: float = 0.0
    top_p: float = 1.0


PROFILES: dict[str, Profile] = {
    "qwen4": Profile(
        model="qwen4:35b-a3b",
        reasoning_effort="xhigh",
        reasoning_levels="low,high,xhigh",
    ),
    "gemma": Profile(
        model="gemma4:31b",
        reasoning_effort="high",
        reasoning_levels="low,high",
        reasoning_location="enable_thinking",
    ),
    "gemma4-26b": Profile(
        model="gemma4:26b",
        reasoning_effort="high",
        reasoning_levels="low,high",
        reasoning_location="enable_thinking",
    ),
}


class MacAnnotateError(Exception):
    """A run that must not start, with the reason."""


def ollama_root(endpoint: str) -> str:
    return re.sub(r"/v1/?$", "", endpoint.rstrip("/"))


def base_url_v1(endpoint: str) -> str:
    return f"{ollama_root(endpoint)}/v1"


def default_endpoint(local: bool = False, platform: str | None = None) -> str:
    plat = platform or sys.platform
    return LOCAL_ENDPOINT if (local or plat == "darwin") else TUNNEL_ENDPOINT


def _api_call(
    endpoint: str,
    path: str,
    payload: dict[str, object] | None = None,
    *,
    timeout: float = 30.0,
) -> dict[str, object]:
    url = ollama_root(endpoint) + path
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json"},
        method="GET" if data is None else "POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.load(resp)


def probe_version(endpoint: str, timeout: float = 3.0) -> str | None:
    try:
        data = _api_call(endpoint, "/api/version", timeout=timeout)
        return str(data.get("version") or "unknown")
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return None


def installed_models(endpoint: str, timeout: float = 10.0) -> list[dict[str, object]]:
    data = _api_call(endpoint, "/api/tags", timeout=timeout)
    models = data.get("models")
    return list(models) if isinstance(models, list) else []


def tag_matches(requested: str, available: set[str]) -> bool:
    candidates = {requested, requested if ":" in requested else f"{requested}:latest"}
    return bool(candidates & available)


def unload_model(endpoint: str, model: str, timeout: float = 60.0) -> bool:
    try:
        _api_call(endpoint, "/api/generate", {"model": model, "keep_alive": 0}, timeout=timeout)
        return True
    except (urllib.error.URLError, TimeoutError, ValueError, OSError):
        return False


def inspect_runtime(endpoint: str, model: str, version: str) -> dict[str, str]:
    """Load `model` and read its exact digest, runner, quantisation and context window."""
    _api_call(endpoint, "/api/generate", {"model": model, "keep_alive": "30m"}, timeout=600.0)
    names = {model, model if ":" in model else f"{model}:latest"}

    ps_models = _api_call(endpoint, "/api/ps", timeout=15.0).get("models")
    loaded = next(
        (
            entry
            for entry in (ps_models if isinstance(ps_models, list) else [])
            if isinstance(entry, dict) and (names & {entry.get("name"), entry.get("model")})
        ),
        None,
    )
    show = _api_call(endpoint, "/api/show", {"model": model}, timeout=30.0)
    details = show.get("details") if isinstance(show.get("details"), dict) else {}

    digest = str((loaded or {}).get("digest") or "")
    if not digest:
        for entry in installed_models(endpoint):
            if names & {entry.get("name"), entry.get("model")}:
                digest = str(entry.get("digest") or "")
                break
    digest = digest.removeprefix("sha256:")
    if len(digest) != 64:
        raise MacAnnotateError(f"Could not read a 64-character SHA-256 digest for {model}.")

    context_length = (loaded or {}).get("context_length")
    if not context_length:
        params = str(show.get("parameters") or "")
        match = re.search(r"^num_ctx\s+(\d+)", params, re.MULTILINE)
        context_length = int(match.group(1)) if match else 0
    if not context_length:
        raise MacAnnotateError(f"Could not determine context length for {model} from /api/ps.")

    runner = str((loaded or {}).get("runner") or details.get("runner") or "unknown")
    quantization = str(details.get("quantization_level") or "unknown")
    return {
        "OLLAMA_BASE_URL": base_url_v1(endpoint),
        "OLLAMA_MODEL_DIGEST": digest.lower(),
        "OLLAMA_VERSION": version,
        "OLLAMA_RUNNER": runner,
        "OLLAMA_QUANTIZATION": quantization,
        "OLLAMA_CONTEXT_LENGTH": str(int(context_length)),
    }


@contextmanager
def ensure_ollama(
    endpoint: str,
    ssh_host: str | None,
    wait_seconds: float = TUNNEL_WAIT_SECONDS,
) -> Iterator[str]:
    """Ensure Ollama answers at `endpoint`, opening `ssh -N <ssh_host>` if needed."""
    version = probe_version(endpoint)
    if version is not None:
        print(f"==> using Ollama {version} at {ollama_root(endpoint)}", flush=True)
        yield version
        return

    if not ssh_host:
        raise MacAnnotateError(
            f"Ollama is not reachable at {ollama_root(endpoint)}. "
            "Check that the shared Ollama service is running on the Mac."
        )

    print(
        f"==> opening SSH tunnel (`ssh -N {ssh_host}`) to {ollama_root(endpoint)}...",
        flush=True,
    )
    proc = subprocess.Popen(
        [
            "ssh",
            "-N",
            "-o",
            "BatchMode=yes",
            "-o",
            "ExitOnForwardFailure=yes",
            "-o",
            "ServerAliveInterval=30",
            ssh_host,
        ],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        deadline = time.monotonic() + wait_seconds
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                err = (proc.stderr.read() if proc.stderr else "").strip()
                raise MacAnnotateError(
                    f"SSH tunnel to {ssh_host} exited with code {proc.returncode}"
                    + (f": {err}" if err else ".")
                )
            version = probe_version(endpoint, timeout=1.5)
            if version is not None:
                print(
                    f"==> connected to Ollama {version} on {ssh_host} via {ollama_root(endpoint)}",
                    flush=True,
                )
                break
            time.sleep(0.3)
        else:
            raise MacAnnotateError(
                f"Timed out waiting for Ollama at {ollama_root(endpoint)} through "
                f"`ssh -N {ssh_host}`. Check university network/VPN and ~/.ssh/config."
            )
        yield version
    finally:
        if proc.poll() is None:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                proc.kill()
        if proc.stderr:
            proc.stderr.close()


def resolve_settings(args: argparse.Namespace) -> dict[str, object]:
    profile = PROFILES[args.profile]
    return {
        "model": args.model or profile.model,
        "reasoning_effort": args.reasoning_effort or profile.reasoning_effort,
        "reasoning_levels": args.levels or profile.reasoning_levels,
        "reasoning_location": args.reasoning_location or profile.reasoning_location,
        "temperature": profile.temperature if args.temperature is None else args.temperature,
        "top_p": profile.top_p if args.top_p is None else args.top_p,
    }


def build_commands(
    python_exe: str,
    args: argparse.Namespace,
    settings: dict[str, object],
    digest: str,
) -> tuple[list[str], list[str]]:
    """Build the exact probe_reasoning.py and 14_llm_annotate.py subprocess commands."""
    probe_cmd = [
        python_exe,
        str(SCRIPTS / "probe_reasoning.py"),
        "--run-id",
        args.run_id,
        "--model",
        str(settings["model"]),
        "--model-revision",
        digest,
        "--reasoning-location",
        str(settings["reasoning_location"]),
        "--levels",
        str(settings["reasoning_levels"]),
        "--speeches",
        str(args.probe_speeches),
        "--spares",
        str(args.probe_spares),
        "--temperature",
        str(settings["temperature"]),
        "--top-p",
        str(settings["top_p"]),
    ]
    annotate_cmd = [
        python_exe,
        str(SCRIPTS / "14_llm_annotate.py"),
        "--run-id",
        args.run_id,
        "--model",
        str(settings["model"]),
        "--reasoning-effort",
        str(settings["reasoning_effort"]),
        "--reasoning-location",
        str(settings["reasoning_location"]),
        "--concurrency",
        str(args.concurrency),
        "--temperature",
        str(settings["temperature"]),
        "--top-p",
        str(settings["top_p"]),
    ]
    if args.limit is not None:
        annotate_cmd += ["--limit", str(args.limit)]
    if args.smoke:
        annotate_cmd.append("--smoke")
    if args.retry_failures:
        annotate_cmd.append("--retry-failures")
    if args.batch_plan is not None:
        annotate_cmd += ["--batch-plan", str(args.batch_plan)]
    if args.batch_index is not None:
        annotate_cmd += ["--batch-index", str(args.batch_index)]
    return probe_cmd, annotate_cmd


def print_installed_models(models: list[dict[str, object]]) -> None:
    if not models:
        print("No models installed on Ollama.")
        return
    print(f"{'Model':<28} {'Size':>8}")
    print(f"{'-' * 28} {'-' * 8}")
    for entry in sorted(models, key=lambda m: str(m.get("name") or "")):
        name = str(entry.get("name") or "")
        size_bytes = int(entry.get("size") or 0)
        size_gb = f"{size_bytes / 1e9:.1f} GB" if size_bytes else "-"
        print(f"{name:<28} {size_gb:>8}")


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python scripts/run_mac_annotate.py",
        description="Run UNSC step 14 (reasoning probe + annotation) against Ollama on the Mac.",
    )
    p.add_argument(
        "--profile",
        choices=tuple(PROFILES),
        default="qwen4",
        help="Named Ollama instrument profile (default: qwen4)",
    )
    p.add_argument("--run-id", help="Stable run id, e.g. 2026-12-17-qwen4-mac-smoke")
    p.add_argument("--model", help="Override the profile's Ollama model tag")
    p.add_argument(
        "--reasoning-effort",
        choices=("low", "medium", "high", "xhigh", "max"),
        help="Override the profile's reasoning effort",
    )
    p.add_argument("--levels", help="Override the profile's comma-separated probe levels")
    p.add_argument(
        "--reasoning-location",
        choices=("request", "chat_template_kwargs", "enable_thinking"),
        help="Override where reasoning effort is placed (default: request for Ollama)",
    )
    p.add_argument("--temperature", type=float, help="Override sampling temperature (default: 0.0)")
    p.add_argument("--top-p", type=float, help="Override top-p (default: 1.0)")
    p.add_argument("--limit", type=int, help="Pilot: the first N genocide-bearing speeches")
    p.add_argument(
        "--smoke",
        action="store_true",
        help="Write under data/interim/model_annotation_smoke; requires --limit",
    )
    p.add_argument("--retry-failures", action="store_true", help="Re-ask only refused speeches")
    p.add_argument("--batch-plan", type=Path, help="Immutable speech assignment plan")
    p.add_argument("--batch-index", type=int, help="Zero-based batch index")
    p.add_argument(
        "--concurrency",
        type=int,
        default=1,
        help="Requests in flight (default: 1; shared Ollama on the Mac allows up to 2)",
    )
    p.add_argument("--probe-speeches", type=int, default=3, help="Speeches for reasoning probe")
    p.add_argument("--probe-spares", type=int, default=2, help="Spare speeches for reasoning probe")
    p.add_argument(
        "--min-ctx",
        type=int,
        default=DEFAULT_MIN_CTX,
        help=f"Minimum context length required (default: {DEFAULT_MIN_CTX})",
    )
    p.add_argument(
        "--hardware",
        default=os.environ.get("OLLAMA_HARDWARE") or "local-ollama",
        help="Hardware description recorded in the manifest's runtime block",
    )
    p.add_argument(
        "--endpoint",
        default=None,
        help=(
            f"Ollama root URL (default: {LOCAL_ENDPOINT} on macOS or --local, "
            f"{TUNNEL_ENDPOINT} through SSH otherwise)"
        ),
    )
    p.add_argument(
        "--local",
        action="store_true",
        help=f"Connect directly to {LOCAL_ENDPOINT} without opening an SSH tunnel",
    )
    p.add_argument(
        "--ssh-host",
        default=os.environ.get("UNSC_OLLAMA_SSH") or DEFAULT_SSH_HOST,
        help=(
            "SSH config host alias for the tunnel when not local "
            f"(default: $UNSC_OLLAMA_SSH or {DEFAULT_SSH_HOST})"
        ),
    )
    p.add_argument(
        "--keep-loaded",
        action="store_true",
        help="Leave the model loaded on the Mac after the run finishes",
    )
    p.add_argument(
        "--list-models",
        action="store_true",
        help="List the models installed on the Mac's Ollama and exit",
    )
    p.add_argument(
        "--dry-run",
        action="store_true",
        help="Print the probe and annotation commands without touching Ollama",
    )
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    endpoint = args.endpoint or default_endpoint(local=args.local)
    use_ssh = None if (args.endpoint or args.local or sys.platform == "darwin") else args.ssh_host

    if not args.list_models and not args.run_id:
        print("Refused: --run-id is required (unless --list-models is given).", file=sys.stderr)
        return 2

    settings = resolve_settings(args)
    if args.dry_run and not args.list_models:
        probe_cmd, annotate_cmd = build_commands(sys.executable, args, settings, "<model-digest>")
        print(f"# OLLAMA_BASE_URL={base_url_v1(endpoint)}")
        print(shlex.join(probe_cmd))
        print(shlex.join(annotate_cmd))
        return 0

    try:
        if not args.list_models:
            check_corpus(SPEECHES_NORM)
        with ensure_ollama(endpoint, use_ssh) as version:
            available = installed_models(endpoint)
            if args.list_models:
                print_installed_models(available)
                return 0
            model = str(settings["model"])
            names = {str(m.get("name") or "") for m in available if m.get("name")}
            if not tag_matches(model, names):
                listed = ", ".join(sorted(names)) or "(none)"
                raise MacAnnotateError(
                    f"Not pulled on the Mac: {model}. Installed models: {listed}."
                )

            try:
                runtime_env = inspect_runtime(endpoint, model, version)
                ctx = int(runtime_env["OLLAMA_CONTEXT_LENGTH"])
                if ctx < args.min_ctx:
                    raise MacAnnotateError(
                        f"Ollama gave {model} a context of {ctx:,} tokens; "
                        f"this run requires at least {args.min_ctx:,} (--min-ctx)."
                    )
                print(
                    f"==> model={model} digest={runtime_env['OLLAMA_MODEL_DIGEST'][:12]} "
                    f"runner={runtime_env['OLLAMA_RUNNER']} "
                    f"quant={runtime_env['OLLAMA_QUANTIZATION']} ctx={ctx:,}",
                    flush=True,
                )
                child_env = {k: v for k, v in os.environ.items() if k != "VLLM_BASE_URL"}
                child_env.update(runtime_env)
                child_env["OLLAMA_HARDWARE"] = args.hardware
                child_env["PYTHONUNBUFFERED"] = "1"

                probe_cmd, annotate_cmd = build_commands(
                    sys.executable, args, settings, runtime_env["OLLAMA_MODEL_DIGEST"]
                )
                for label, cmd in (("reasoning probe", probe_cmd), ("annotation", annotate_cmd)):
                    print(f"==> running {label}: {shlex.join(cmd)}", flush=True)
                    rc = subprocess.call(cmd, cwd=ROOT, env=child_env)
                    if rc != 0:
                        return rc
                return 0
            finally:
                if not args.keep_loaded and unload_model(endpoint, model):
                    print(f"==> unloaded {model} from Mac Ollama", flush=True)
    except (MacAnnotateError, ValueError, FileNotFoundError) as error:
        print(f"Refused: {error}", file=sys.stderr)
        return 2
    except (urllib.error.URLError, TimeoutError, OSError) as error:
        print(f"Refused: Ollama at {ollama_root(endpoint)}: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
