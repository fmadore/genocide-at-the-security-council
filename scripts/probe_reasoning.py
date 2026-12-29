"""Demonstrate a served model's reasoning ladder before an annotation run.

The probe sends the same small set of corpus speeches at every declared level,
records latency and reported reasoning tokens, and refuses a flat ladder. Its
artefact lives under ``data/interim``: it is operational evidence, never a
model annotation and never input to a published figure.

The speeches are the first `--speeches` genocide-bearing speeches in corpus
order, from a pool that holds `--spares` more. A speech whose answer is cut
off at the output limit or fails response validation at any level is skipped,
recorded under `skipped` with the level and reason, and the next in the pool
takes its place; if fewer than `--speeches` pass validation across every level,
the probe fails. Gemma, thinking at temperature 0, can reason until the limit
on one particular text (on v6.0's SC00211-01-007, the first in the corpus, it
did), and other models can fail a codebook check on a single speech at a low
reasoning level: that says something about the speech, which step 14 records as
a failure, not about whether the ladder works. The pool, not the speeches that
were answered, is what the probe's identity and step 14 bind.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import time
from datetime import UTC, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import (
    annotate,
    annotation_runtime,
    annotation_transport,
    artifacts,
    audit,
    console,
    llm,
    model_runs,
    probes,
    prompts,
    run_store,
)
from lib.annotation_transport import MAX_OUTPUT_TOKENS
from lib.paths import INTERIM, rel
from lib.text import sentence_spans

STORE = model_runs.STORE
PROMPT = model_runs.PROMPT
REFERENTS = model_runs.REFERENTS
PROBES = INTERIM / "model_annotation_probes"


def run(args: argparse.Namespace) -> None:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args.run_id):
        console.fail("run-id must be a single safe directory name")
    if args.speeches < 1:
        console.fail("--speeches must be at least 1")
    if args.spares < 0:
        console.fail("--spares cannot be negative")
    levels = [level.strip() for level in args.levels.split(",") if level.strip()]
    if len(levels) < 2 or len(levels) != len(set(levels)):
        console.fail("The reasoning probe needs at least two distinct levels")
    destination = PROBES / args.run_id / "probe.json"
    identity = {
        "model": args.model,
        "model_revision": args.model_revision,
        "reasoning_location": args.reasoning_location,
        "levels_requested": levels,
        "speeches_per_level": args.speeches,
        "candidates": args.speeches + args.spares,
    }
    pack = prompts.load_prompt(PROMPT)
    referent_list = audit.read_referent_list(REFERENTS)
    referents = referent_list.current
    table = llm.render_referents(llm.read_referent_table(REFERENTS))
    _, speeches, _ = annotate.gather(args.speeches + args.spares)
    runtime_args = argparse.Namespace(**vars(args), reasoning_effort=levels[-1])
    identity.update({
        "prompt_sha256": pack.sha256,
        "referents_sha256": artifacts.sha256(REFERENTS),
        "schema_version": llm.SCHEMA_VERSION,
        "runtime": annotation_runtime.runtime_record(runtime_args),
        "population": [item.occurrence_id for speech in speeches for item in speech.occurrences],
        "requests": [
            llm.request_body(
                llm.build_request(
                    speech.meta, speech.body, speech.occurrences, pack, table,
                    referent_ids=sorted(referents),
                ),
                model=args.model, reasoning_effort=level,
                reasoning_location=args.reasoning_location,
                max_output_tokens=annotate.output_ceiling(speech, MAX_OUTPUT_TOKENS),
                temperature=args.temperature, top_p=args.top_p,
                top_k=getattr(args, "top_k", None),
            )
            for level in levels for speech in speeches
        ],
    })
    identity["requests_sha256"] = run_store.digest(identity.pop("requests"))
    identity_sha256 = run_store.digest(identity)
    if destination.is_file():
        existing = json.loads(destination.read_text(encoding="utf-8"))
        if existing.get("identity_sha256") == identity_sha256 and existing.get("passed"):
            console.info(f"reusing passed reasoning probe {rel(destination)}")
            return
    api = annotation_transport.client()
    observations: list[dict[str, object]] = []
    used: list[str] = []
    skipped: list[dict[str, object]] = []

    # Speech by speech, every level in turn, so that a speech cut off at one
    # level leaves no observation behind at the others.
    for speech in speeches:
        if len(used) == args.speeches:
            break
        console.step(f"Probing {speech.custom_id} at {', '.join(levels)}")
        answered: list[dict[str, object]] = []
        for level in levels:
            request = llm.build_request(
                speech.meta, speech.body, speech.occurrences, pack, table,
                referent_ids=sorted(referents),
            )
            body = llm.request_body(
                request,
                model=args.model,
                reasoning_effort=level,
                reasoning_location=args.reasoning_location,
                max_output_tokens=annotate.output_ceiling(speech, MAX_OUTPUT_TOKENS),
                temperature=args.temperature,
                top_p=args.top_p,
                top_k=getattr(args, "top_k", None),
            )
            started = time.perf_counter()
            response = api.responses.create(**llm.sdk_request_kwargs(body)).model_dump(mode="json")
            elapsed = time.perf_counter() - started
            usage = annotation_transport.usage_of(response)
            try:
                text = annotation_transport.output_text(response)
                llm.validate_response(
                    text,
                    ordinals=[item.ordinal for item in speech.occurrences],
                    referents=referents,
                    sentences=(
                        len(sentence_spans(speech.body))
                        if prompts.SENTENCE_EVIDENCE in pack.constraints
                        else 0
                    ),
                )
            except (annotation_transport.ResponseTruncated, ValueError, KeyError) as error:
                console.warn(
                    f"{speech.custom_id} failed at {level} ({error}); the next speech takes its place"
                )
                skipped.append(
                    {
                        "custom_id": speech.custom_id,
                        "level": level,
                        "reason": str(error),
                        "output_tokens": usage["output_tokens"],
                    }
                )
                break
            obs: dict[str, object] = {
                "level": level,
                "custom_id": speech.custom_id,
                "latency_seconds": round(elapsed, 3),
                "reasoning_tokens": usage["reasoning_tokens"],
                "output_tokens": usage["output_tokens"],
            }
            if chars := annotation_transport.reasoning_chars(response):
                obs["reasoning_chars"] = chars
            answered.append(obs)
        else:
            observations.extend(answered)
            used.append(speech.custom_id)
    if len(used) < args.speeches:
        console.fail(
            f"only {len(used)} of {args.speeches} probe speeches passed validation across every level",
            [f"{item['custom_id']} at {item['level']}: {item['reason']}" for item in skipped],
        )

    assessment = probes.assess_ladder(observations, levels)
    artefact = {
        **identity,
        "identity_sha256": identity_sha256,
        "created": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "prompt_sha256": pack.sha256,
        "sampling": {
            "temperature": args.temperature,
            "top_p": args.top_p,
            **({"top_k": args.top_k} if getattr(args, "top_k", None) is not None else {}),
        },
        "speeches": used,
        "skipped": skipped,
        "observations": observations,
        **assessment,
    }
    artifacts.atomic_write_json(destination, artefact, indent=1)
    if not assessment["passed"]:
        console.fail(
            "Reasoning ladder does not demonstrate the requested top setting; refusing the annotation run",
            [f"paired depth did not increase consistently, or the top median was not maximal; see {rel(destination)}"],
        )
    console.info(f"reasoning ladder demonstrated in {rel(destination)}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--model-revision", required=True)
    parser.add_argument("--reasoning-location", required=True, choices=("request", "chat_template_kwargs", "enable_thinking"))
    parser.add_argument("--levels", required=True, help="comma-separated ladder, from lowest to highest")
    parser.add_argument("--speeches", type=int, default=3)
    parser.add_argument("--spares", type=int, default=2,
                        help="speeches beyond --speeches that may stand in for one cut off")
    parser.add_argument("--temperature", type=float, required=True)
    parser.add_argument("--top-p", type=float, required=True)
    parser.add_argument("--top-k", type=int, default=None)
    run(parser.parse_args())


if __name__ == "__main__":
    main()
