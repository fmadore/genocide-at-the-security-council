"""What the two local runners of step 14 share: the commands, and running them.

`run_mac_annotate.py` (Ollama) and `run_mistral_annotate.py` differ in how they
reach a server and in the settings that server accepts. Both then run the same
reasoning probe and the same annotator, with the same scope options, so that a
run differs by its instrument and never by how it was launched.
"""

from __future__ import annotations

import argparse
import shlex
import subprocess
from collections.abc import Iterable, Mapping
from pathlib import Path

from .paths import ROOT

SCRIPTS = ROOT / "scripts"


def add_run_arguments(
    parser: argparse.ArgumentParser, *, concurrency: int, concurrency_help: str
) -> None:
    """The options that say what to ask about, whichever server answers."""
    parser.add_argument("--limit", type=int, help="Pilot: the first N genocide-bearing speeches")
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="Write under data/interim/model_annotation_smoke; requires --limit",
    )
    parser.add_argument("--retry-failures", action="store_true", help="Re-ask only refused speeches")
    parser.add_argument("--batch-plan", type=Path, help="Immutable speech assignment plan")
    parser.add_argument("--batch-index", type=int, help="Zero-based batch index")
    parser.add_argument("--concurrency", type=int, default=concurrency, help=concurrency_help)
    parser.add_argument(
        "--probe-speeches", type=int, default=3, help="Speeches for reasoning probe"
    )
    parser.add_argument(
        "--probe-spares", type=int, default=2, help="Spare speeches for reasoning probe"
    )


def build_commands(
    python_exe: str,
    args: argparse.Namespace,
    settings: Mapping[str, object],
    model_revision: str,
) -> tuple[list[str], list[str]]:
    """The exact probe_reasoning.py and 14_llm_annotate.py commands."""
    instrument = [
        "--run-id",
        args.run_id,
        "--model",
        str(settings["model"]),
    ]
    sampling = [
        "--temperature",
        str(settings["temperature"]),
        "--top-p",
        str(settings["top_p"]),
    ]
    probe = [
        python_exe,
        str(SCRIPTS / "probe_reasoning.py"),
        *instrument,
        "--model-revision",
        model_revision,
        "--reasoning-location",
        str(settings["reasoning_location"]),
        "--levels",
        str(settings["reasoning_levels"]),
        "--speeches",
        str(args.probe_speeches),
        "--spares",
        str(args.probe_spares),
        *sampling,
    ]
    annotate = [
        python_exe,
        str(SCRIPTS / "14_llm_annotate.py"),
        *instrument,
        "--reasoning-effort",
        str(settings["reasoning_effort"]),
        "--reasoning-location",
        str(settings["reasoning_location"]),
        "--concurrency",
        str(args.concurrency),
        *sampling,
    ]
    if args.limit is not None:
        annotate += ["--limit", str(args.limit)]
    if args.smoke:
        annotate.append("--smoke")
    if args.retry_failures:
        annotate.append("--retry-failures")
    if args.batch_plan is not None:
        annotate += ["--batch-plan", str(args.batch_plan)]
    if args.batch_index is not None:
        annotate += ["--batch-index", str(args.batch_index)]
    return probe, annotate


def show(route: str, url: str, commands: Iterable[list[str]]) -> None:
    """What a dry run prints: the route, then each command."""
    print(f"# {route}={url}")
    for command in commands:
        print(shlex.join(command))


def run_steps(steps: Iterable[tuple[str, list[str]]], env: Mapping[str, str]) -> int:
    """Run each named command in turn, stopping at the first that fails."""
    for label, command in steps:
        print(f"==> running {label}: {shlex.join(command)}", flush=True)
        code = subprocess.call(command, cwd=ROOT, env=dict(env))
        if code != 0:
            return code
    return 0
