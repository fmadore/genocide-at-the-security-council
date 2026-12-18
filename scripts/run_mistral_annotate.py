#!/usr/bin/env python3
"""Run step 14 (genocide annotation) through the Mistral 5 API (synchronous or Batch).

Runs the same corpus preflight, reasoning-ladder probe (`scripts/probe_reasoning.py`),
and durable checkpointing annotator (`scripts/14_llm_annotate.py`) as Festus/vLLM and
Mac/Ollama, using only the repository's byte-locked Python environment (stdlib HTTP,
no extra SDK).

Mistral 5 models (`mistral-5-0-flash`, `mistral-5-0-nano`) accept `reasoning_effort`
in (`low`, `high`, `max`) and control temperature via `reasoning_effort` (`temperature`
must be `1.0`). Pass `--batch` to use Mistral's asynchronous Batch API at **50% off
list prices** (about USD 11 for all 4,576 speeches with `mistral-5-0-flash`).

Examples:

    # Dry run (prints the probe and annotation commands without calling the API):
    python scripts/run_mistral_annotate.py --profile mistral5-flash \\
        --run-id 2026-12-18-mistral5-smoke --limit 3 --smoke --dry-run

    # Bounded synchronous smoke test (writes only under data/interim/):
    python scripts/run_mistral_annotate.py --profile mistral5-flash \\
        --run-id 2026-12-18-mistral5-smoke --limit 3 --smoke

    # Full run through the Batch API (50% off; pass --no-wait and collect with --batch --poll):
    python scripts/run_mistral_annotate.py --profile mistral5-flash \\
        --run-id 2026-12-18-mistral5-flash --batch

Requires `MISTRAL_API_KEY` in the environment (or in the git-ignored `.env` file).
"""

from __future__ import annotations

import argparse
import os
import shlex
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from lib.paths import SPEECHES_NORM  # noqa: E402
from preflight_annotation import check_corpus  # noqa: E402

DEFAULT_BASE_URL = "https://api.mistral.ai"


@dataclass(frozen=True)
class Profile:
    """Named Mistral 5 API instrument profile."""

    model: str
    reasoning_effort: str = "max"
    reasoning_levels: str = "low,high,max"
    temperature: float = 1.0
    top_p: float = 1.0


PROFILES: dict[str, Profile] = {
    "mistral5-flash": Profile(model="mistral-5-0-flash"),
    "mistral5-nano": Profile(model="mistral-5-0-nano"),
}


def load_dotenv_key(env_path: Path, name: str) -> str | None:
    """Read one KEY=VALUE from `.env` if present, without clobbering the environment."""
    if not env_path.is_file():
        return None
    for raw in env_path.read_text(encoding="utf-8").splitlines():
        line = raw.split("#", 1)[0].strip()
        if "=" not in line:
            continue
        key, val = line.split("=", 1)
        if key.strip() == name:
            return val.strip().strip('"').strip("'")
    return None


def resolve_settings(args: argparse.Namespace) -> dict[str, object]:
    profile = PROFILES[args.profile]
    effort = args.reasoning_effort or profile.reasoning_effort
    if args.levels:
        levels = args.levels
    elif effort == "high":
        levels = "low,high"
    else:
        levels = profile.reasoning_levels
    return {
        "model": args.model or profile.model,
        "reasoning_effort": effort,
        "reasoning_levels": levels,
        "temperature": profile.temperature,
        "top_p": profile.top_p if args.top_p is None else args.top_p,
    }


def build_commands(
    python_exe: str,
    args: argparse.Namespace,
    settings: dict[str, object],
) -> tuple[list[str], list[str]]:
    probe_cmd = [
        python_exe,
        str(SCRIPTS / "probe_reasoning.py"),
        "--run-id",
        args.run_id,
        "--model",
        str(settings["model"]),
        "--model-revision",
        "mistral-api",
        "--reasoning-location",
        "request",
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
        "request",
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
    if args.batch:
        annotate_cmd.append("--batch")
    if args.poll is not None:
        annotate_cmd += ["--poll"] if args.poll == "auto" else ["--poll", args.poll]
    if args.no_wait:
        annotate_cmd.append("--no-wait")
    if args.poll_interval != 15.0:
        annotate_cmd += ["--poll-interval", str(args.poll_interval)]
    return probe_cmd, annotate_cmd


def parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="python scripts/run_mistral_annotate.py",
        description="Run UNSC step 14 (reasoning probe + annotation) via the Mistral 5 API.",
    )
    p.add_argument(
        "--profile",
        choices=tuple(PROFILES),
        default="mistral5-flash",
        help="Named Mistral 5 instrument profile (default: mistral5-flash)",
    )
    p.add_argument("--run-id", required=True, help="Stable run id, e.g. 2026-12-18-mistral5-smoke")
    p.add_argument("--model", help="Override the profile's Mistral model id")
    p.add_argument(
        "--reasoning-effort",
        choices=("low", "high", "max"),
        help="Override the profile's reasoning effort (default: max)",
    )
    p.add_argument("--levels", help="Override the comma-separated probe levels (default: low,high,max)")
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
    p.add_argument("--concurrency", type=int, default=4, help="Synchronous requests in flight (default: 4)")
    p.add_argument("--probe-speeches", type=int, default=3, help="Speeches for reasoning probe")
    p.add_argument("--probe-spares", type=int, default=2, help="Spare speeches for reasoning probe")
    p.add_argument(
        "--batch",
        action="store_true",
        help="Use Mistral's asynchronous Batch API (50%% off list prices)",
    )
    p.add_argument(
        "--poll",
        nargs="?",
        const="auto",
        default=None,
        metavar="JOB_ID",
        help="Poll/collect an existing Mistral batch job (default: latest batch_id in manifest)",
    )
    p.add_argument(
        "--no-wait",
        action="store_true",
        help="Return after submitting (or checking) a Mistral batch job",
    )
    p.add_argument(
        "--poll-interval",
        type=float,
        default=15.0,
        help="Seconds between Mistral batch status checks (default: 15)",
    )
    p.add_argument(
        "--base-url",
        default=os.environ.get("MISTRAL_BASE_URL") or DEFAULT_BASE_URL,
        help=f"Mistral API base URL (default: {DEFAULT_BASE_URL})",
    )
    p.add_argument("--dry-run", action="store_true", help="Print commands without calling the API")
    return p


def main(argv: list[str] | None = None) -> int:
    args = parser().parse_args(argv)
    settings = resolve_settings(args)
    probe_cmd, annotate_cmd = build_commands(sys.executable, args, settings)

    if args.dry_run:
        print(f"# MISTRAL_BASE_URL={args.base_url}")
        print(shlex.join(probe_cmd))
        print(shlex.join(annotate_cmd))
        return 0

    api_key = os.environ.get("MISTRAL_API_KEY") or load_dotenv_key(ROOT / ".env", "MISTRAL_API_KEY")
    if not api_key:
        print("Refused: MISTRAL_API_KEY is not set in the environment or .env.", file=sys.stderr)
        return 2

    try:
        check_corpus(SPEECHES_NORM)
    except (ValueError, FileNotFoundError) as error:
        print(f"Refused: {error}", file=sys.stderr)
        return 2

    child_env = {
        k: v for k, v in os.environ.items() if k not in ("VLLM_BASE_URL", "OLLAMA_BASE_URL")
    }
    child_env["MISTRAL_BASE_URL"] = args.base_url
    child_env["MISTRAL_API_KEY"] = api_key
    child_env["PYTHONUNBUFFERED"] = "1"

    steps = [("annotation", annotate_cmd)] if args.poll is not None else [
        ("reasoning probe", probe_cmd),
        ("annotation", annotate_cmd),
    ]
    for label, cmd in steps:
        print(f"==> running {label}: {shlex.join(cmd)}", flush=True)
        rc = subprocess.call(cmd, cwd=ROOT, env=child_env)
        if rc != 0:
            return rc
    return 0


if __name__ == "__main__":
    sys.exit(main())
