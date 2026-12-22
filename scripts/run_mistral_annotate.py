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

    # Full run through the Batch API (50% off). Repeating it, or adding --poll,
    # collects a job already submitted; neither submits a second one:
    python scripts/run_mistral_annotate.py --profile mistral5-flash \\
        --run-id 2026-12-18-mistral5-flash --batch

Requires `MISTRAL_API_KEY` in the environment (or in the git-ignored `.env` file).
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from lib import annotation_runner, annotation_transport  # noqa: E402
from lib.paths import SPEECHES_NORM  # noqa: E402
from preflight_annotation import check_corpus  # noqa: E402

DEFAULT_BASE_URL = "https://api.mistral.ai"

_ASSIGNMENT = re.compile(r"\s*(?:export\s+)?(?P<name>\w+)\s*=\s*(?P<value>.*)")
_QUOTED = re.compile(r"""(?P<quote>["'])(?P<text>.*?)(?P=quote)\s*(?:#.*)?$""")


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
    """One variable of `.env`, which `scripts/cluster/env.sh` sources as shell.

    `export` is optional, quotes are not part of the value, a `#` starts a
    comment only after a space and outside quotes, and the last assignment wins.
    """
    if not env_path.is_file():
        return None
    value = None
    for line in env_path.read_text(encoding="utf-8-sig").splitlines():
        match = _ASSIGNMENT.match(line)
        if match is None or match["name"] != name:
            continue
        quoted = _QUOTED.match(match["value"])
        value = quoted["text"] if quoted else re.split(r"(?:^|\s)#", match["value"], maxsplit=1)[0]
        value = value.strip()
    return value or None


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
        "reasoning_location": "request",
        "temperature": profile.temperature,
        "top_p": profile.top_p if args.top_p is None else args.top_p,
    }


def build_commands(
    python_exe: str,
    args: argparse.Namespace,
    settings: dict[str, object],
) -> tuple[list[str], list[str]]:
    """The shared commands, plus what the Batch API adds to the annotator's."""
    probe_cmd, annotate_cmd = annotation_runner.build_commands(
        python_exe, args, settings, "mistral-api"
    )
    if args.batch:
        annotate_cmd.append("--batch")
    if args.poll is not None:
        annotate_cmd += ["--poll"] if args.poll == "auto" else ["--poll", args.poll]
    if args.abandon_job is not None:
        annotate_cmd += ["--abandon-job", args.abandon_job]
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
    annotation_runner.add_run_arguments(
        p, concurrency=4, concurrency_help="Synchronous requests in flight (default: 4)"
    )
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
        help="Collect a Mistral batch job, submitting nothing; implies --batch "
        "(default: every job of this run not collected yet)",
    )
    p.add_argument(
        "--abandon-job",
        metavar="JOB_ID",
        help="Give up on a recorded batch job the server has lost, so --batch can submit again",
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
    cli = parser()
    args = cli.parse_args(argv)
    # Refused here as well as in step 14, which runs only after a paid probe.
    if args.no_wait and not args.batch and args.poll is None:
        cli.error("--no-wait needs --batch or --poll")
    if problem := annotation_transport.hosted_url_problem(args.base_url):
        cli.error(f"--base-url is refused: {problem}")
    settings = resolve_settings(args)
    probe_cmd, annotate_cmd = build_commands(sys.executable, args, settings)

    if args.dry_run:
        annotation_runner.show("MISTRAL_BASE_URL", args.base_url, (probe_cmd, annotate_cmd))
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

    # Neither asks a speech anything, so neither needs the probe run again.
    collecting = args.poll is not None or args.abandon_job is not None
    steps = [("annotation", annotate_cmd)]
    if not collecting:
        steps.insert(0, ("reasoning probe", probe_cmd))
    return annotation_runner.run_steps(steps, child_env)


if __name__ == "__main__":
    sys.exit(main())
