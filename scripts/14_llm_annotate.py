"""Annotate every `genocide` occurrence through a local vLLM server.

**This step is never run by CI and never run by the deploy.** It is the only
thing in the repository that writes model interpretations, and the GitHub Pages
build never runs it. What it produces is therefore a *committed input* —
`model_annotations/genocide/runs/<run_id>/` — read by `15_usage.py` exactly as
the human annotations under `annotations/` are read by 03. See
`model_annotations/README.md`, and docs/PLAN.md §5: no model output may
overwrite corpus text, lexicon counts or human annotations. Nothing here writes
into `annotations/`, into any parquet, or into any lexicon artefact.

The OpenAI-compatible base URL is read from `VLLM_BASE_URL` in the environment,
never from an argument. The server normally binds to loopback on the compute
node, so the annotation job needs no API key and exposes no port. The model id
is still an explicit argument because it identifies the analytical instrument.

A speech whose response fails validation contributes no rows. It is recorded in
`failures.jsonl` with the reason and left absent, because the alternative — a
repaired or retried-until-plausible annotation — is an annotation nobody wrote.
15 reports the resulting coverage gap.

Usage:
    export VLLM_BASE_URL=http://127.0.0.1:8000/v1
    python scripts/14_llm_annotate.py --run-id 2026-09-05-qwen-pilot \\
        --model Qwen/Qwen3.8-27B --reasoning-effort xhigh --limit 25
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
    prompts,
    run_store,
)
from lib.annotate import Outcome, Speech
from lib.annotation_transport import MAX_OUTPUT_TOKENS
from lib.paths import INTERIM, ensure_dirs, rel

#: The population, columns, ceiling and manifest live in `lib.annotate`, where
#: transport-independent run rules cannot drift from this entry point; the
#: store's files are named in `lib.model_runs`.
TERM = annotate.TERM
COLUMNS = annotate.COLUMNS

STORE = model_runs.STORE
PROMPT = model_runs.PROMPT
RUNS = model_runs.RUNS
SMOKE_RUNS = model_runs.SMOKE_RUNS
CURRENT_RUN = model_runs.CURRENT_RUN
REFERENTS = model_runs.REFERENTS

#: Raw API bodies, for debugging one run rather than for citing it. Under
#: `data/interim/`, which `.gitignore` excludes: they are large, and they carry
#: nothing the validated rows do not.
RAW = INTERIM / "llm_raw"


def run(args: argparse.Namespace) -> None:
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._-]*", args.run_id):
        console.fail("run-id must be a single safe directory name")
    directory = (SMOKE_RUNS if args.smoke else RUNS) / args.run_id
    with run_store.writer(directory):
        _run(args)


def _run(args: argparse.Namespace) -> None:
    ensure_dirs()
    if args.concurrency < 1:
        console.fail("--concurrency must be at least 1")
    if args.limit is not None and args.limit < 1:
        console.fail("--limit must be at least 1")
    if args.temperature < 0 or not 0 < args.top_p <= 1:
        console.fail("sampling values are invalid", ["temperature must be >= 0 and top-p in (0, 1]"])
    if args.smoke and args.limit is None:
        console.fail("--smoke requires --limit", ["a smoke run must never cover the full corpus"])
    mode = annotation_transport.backend_name()

    directory = (SMOKE_RUNS if args.smoke else RUNS) / args.run_id
    paths = annotation_runtime.run_files(directory)

    console.step("Reading the prompt and the controlled referents")
    pack = prompts.load_prompt(PROMPT)
    # Current identifiers only, on both paths: the table the model is shown and
    # the set its answers are checked against are the same list, so a retired
    # category cannot be chosen and cannot be accepted if it somehow is.
    referent_list = audit.read_referent_list(REFERENTS)
    referents = referent_list.current
    table = llm.render_referents(llm.read_referent_table(REFERENTS))
    referents_sha256 = artifacts.sha256(REFERENTS)
    console.info(f"prompt version {pack.version}, sha256 {pack.sha256[:12]}")
    console.info(
        f"referent list v{referent_list.version}: {len(referents)} offered, "
        f"sha256 {referents_sha256[:12]}"
    )

    runtime = annotation_runtime.runtime_record(args)
    probe_path = INTERIM / "model_annotation_probes" / args.run_id / "probe.json"
    probe = json.loads(probe_path.read_text(encoding="utf-8")) if probe_path.exists() else {}
    if not (
        probe.get("passed") and probe.get("identity_sha256")
        and probe.get("prompt_sha256") == pack.sha256
        and probe.get("referents_sha256") == referents_sha256
        and probe.get("runtime") == runtime
        and probe.get("schema_version") == llm.SCHEMA_VERSION
    ):
        console.fail("A matching passed reasoning probe is required; run submit_annotate.sh first")

    console.step("Enumerating the term")
    everything, speeches, lexicon_version = annotate.gather(args.limit)
    batch_plan = getattr(args, "batch_plan", None)
    batch_index = getattr(args, "batch_index", None)
    batch_identity = None
    if batch_plan is not None or batch_index is not None:
        from lib import annotation_batches
        if batch_plan is None or batch_index is None or args.limit is not None or args.smoke:
            console.fail("Use --batch-plan and --batch-index together, without --limit or --smoke")
        document = json.loads(Path(batch_plan).read_text(encoding="utf-8"))
        speeches = annotation_batches.select(document, everything, batch_index)
        batch_identity = {"plan_sha256": run_store.digest(document), "index": batch_index}
    scope = {speech.custom_id: speech for speech in speeches}
    enumerated = [item for speech in everything for item in speech.occurrences]
    probe_requests = [
        llm.request_body(
            llm.build_request(speech.meta, speech.body, speech.occurrences, pack, table, referent_ids=sorted(referents)),
            model=args.model, reasoning_effort=level,
            reasoning_location=args.reasoning_location,
            max_output_tokens=annotate.output_ceiling(speech, MAX_OUTPUT_TOKENS),
            temperature=args.temperature, top_p=args.top_p,
        )
        for level in probe.get("levels_requested", [])
        # The probe's whole pool, spares included, as its identity binds it.
        for speech in everything[:int(probe.get("candidates", probe.get("speeches_per_level", 0)))]
    ]
    if not probe_requests or run_store.digest(probe_requests) != probe.get("requests_sha256"):
        console.fail("Probe speech inputs changed; run the reasoning probe again")
    identity = {
        "run_id": args.run_id,
        "prompt_sha256": pack.sha256,
        "referents_sha256": referents_sha256,
        "schema_version": llm.SCHEMA_VERSION,
        "lexicon_version": lexicon_version,
        # A top-up plan asks about part of the corpus, and its batches are
        # merged over the population it planned; any other run, the corpus's.
        "population": (
            document["population"] if batch_identity is not None and "top_up" in document
            else sorted(item.occurrence_id for item in enumerated)
        ),
        "selected_speeches": sorted(scope),
        "requests_sha256": run_store.digest([
            llm.request_body(
                llm.build_request(speech.meta, speech.body, speech.occurrences, pack, table, referent_ids=sorted(referents)),
                model=args.model, reasoning_effort=args.reasoning_effort,
                reasoning_location=args.reasoning_location,
                max_output_tokens=annotate.output_ceiling(speech, MAX_OUTPUT_TOKENS),
                temperature=args.temperature, top_p=args.top_p,
            ) for speech in speeches
        ]),
        "runtime": runtime,
        "probe_sha256": artifacts.sha256(probe_path),
    }
    if batch_identity is not None:
        identity["batch"] = batch_identity
    identity_digest = run_store.bind_identity(directory, identity)
    run_store.recover(directory)
    previous = annotate.read_manifest(paths["manifest"])
    annotate.refuse_mismatch(previous, args.run_id, args.model, pack.sha256)

    meta = llm.RunMeta(
        run_id=args.run_id,
        model=args.model,
        prompt_version=pack.version,
        prompt_sha256=pack.sha256,
        reasoning_effort=args.reasoning_effort,
        lexicon_version=str(lexicon_version),
        referents_version=str(referent_list.version),
        term=TERM,
        annotated_at=datetime.now(UTC).date().isoformat(),
    )

    console.step("Choosing what still has to be asked")
    already = model_runs.completed(
        paths["annotations"], enumerated, prompt_sha256=pack.sha256, model=args.model
    )
    remaining = [speech for speech in speeches if speech.filename not in already]
    refused = {str(row.get("custom_id", "")) for row in model_runs.read_rows(paths["failures"])}
    if args.retry_failures:
        remaining = [speech for speech in remaining if speech.custom_id in refused]
        console.info(f"--retry-failures: {len(remaining):,} previously refused speeches")
    console.info(f"{len(already):,} speeches already annotated, {len(remaining):,} to go")

    raw = RAW / args.run_id
    raw.mkdir(parents=True, exist_ok=True)

    def build(speech: Speech) -> llm.SpeechRequest:
        return llm.build_request(
            speech.meta, speech.body, speech.occurrences, pack, table, referent_ids=sorted(referents)
        )

    record = annotation_runtime.RunRecord(
        directory,
        speeches,
        meta=meta,
        previous=previous,
        already=frozenset(already),
        referents=referents,
        referents_sha256=referents_sha256,
        constraints=pack.constraints,
        runtime=runtime,
        identity_sha256=identity_digest,
        probe_sha256=str(identity["probe_sha256"]),
        mode=mode,
        limit=args.limit,
    )

    use_batch = bool(getattr(args, "batch", False))
    if use_batch and mode != "mistral":
        console.fail("--batch is supported only with the Mistral API backend (MISTRAL_BASE_URL)")
    if use_batch:
        record.mode = "mistral-batch"

    if not remaining and not getattr(args, "poll", None):
        console.step("Nothing left to ask")
        record.checkpoint(Outcome())
    elif use_batch:
        api = annotation_transport.client()
        assert isinstance(api, annotation_transport.MistralClient)
        poll_arg = getattr(args, "poll", None)
        no_wait = bool(getattr(args, "no_wait", False))
        poll_interval = float(getattr(args, "poll_interval", 15.0))
        if poll_arg is not None:
            if poll_arg == "auto":
                recorded_batches = record.manifest.get("batch_ids") or []
                if not recorded_batches:
                    console.fail("No batch_ids in manifest.json to poll; submit a batch first")
                job_id = str(recorded_batches[-1])
            else:
                job_id = str(poll_arg)
            console.step(f"Polling Mistral batch job {job_id}")
        else:
            lines = [
                {
                    "custom_id": speech.custom_id,
                    "body": annotation_transport.mistral_chat_body(
                        llm.request_body(
                            build(speech),
                            model=args.model,
                            reasoning_effort=args.reasoning_effort,
                            max_output_tokens=annotate.output_ceiling(speech, MAX_OUTPUT_TOKENS),
                            reasoning_location=args.reasoning_location,
                            temperature=args.temperature,
                            top_p=args.top_p,
                        )
                    ),
                }
                for speech in remaining
            ]
            console.step(f"Submitting {len(lines):,} speeches to Mistral Batch API (50% off)")
            file_id = api.responses.upload_batch_file(annotation_transport.batch_payload(lines))
            job = api.responses.create_batch_job(
                file_id,
                model=args.model,
                metadata={"run_id": args.run_id, "prompt_sha256": pack.sha256[:12]},
            )
            job_id = str(job["id"])
            console.info(f"batch job {job_id} queued (file {file_id})")
            record.checkpoint(Outcome(requests=len(lines)), batch_ids=[job_id])
            if no_wait:
                console.info(f"resume with --batch --poll {job_id}")
                return

        while True:
            status_doc = api.responses.get_batch_job(job_id)
            state = str(status_doc.get("status") or "")
            done_n = status_doc.get("completed_requests", 0)
            total_n = status_doc.get("total_requests", len(remaining))
            console.info(f"batch {job_id}: {state} ({done_n}/{total_n})")
            if state not in ("QUEUED", "RUNNING", "CANCELLATION_REQUESTED"):
                break
            if no_wait:
                return
            time.sleep(poll_interval)
        if state != "SUCCESS":
            console.fail(f"Mistral batch job {job_id} ended with status {state}")

        raw_file = raw / f"batch-{job_id}.jsonl"
        out_rows = (
            api.responses.download_file_jsonl(str(status_doc["output_file"]))
            if status_doc.get("output_file")
            else []
        )
        err_rows = (
            api.responses.download_file_jsonl(str(status_doc["error_file"]))
            if status_doc.get("error_file")
            else []
        )
        for row in out_rows:
            cid = str(row.get("custom_id") or "")
            resp = row.get("response") if isinstance(row.get("response"), dict) else {}
            status_code = int(resp.get("status_code") or 0)
            body = resp.get("body") if isinstance(resp.get("body"), dict) else {}
            if status_code == 200 and body:
                converted = annotation_transport.mistral_to_responses(body)
                model_runs.append_rows(
                    raw_file,
                    [{"custom_id": cid, "response": {"status_code": 200, "body": converted}}],
                )
                record.checkpoint(Outcome(responses={cid: converted}), batch_ids=[job_id])
            else:
                record.checkpoint(
                    Outcome(
                        failures=[
                            {
                                "custom_id": cid,
                                "kind": "transport_refusal",
                                "reason": f"HTTP {status_code}: {body}"[:300],
                                "batch": job_id,
                            }
                        ]
                    ),
                    batch_ids=[job_id],
                )
        for row in err_rows:
            cid = str(row.get("custom_id") or "")
            record.checkpoint(
                Outcome(
                    failures=[
                        {
                            "custom_id": cid,
                            "kind": "transport_refusal",
                            "reason": str(row.get("error") or row)[:300],
                            "batch": job_id,
                        }
                    ]
                ),
                batch_ids=[job_id],
            )
    else:
        console.step(f"Asking {len(remaining):,} speeches directly ({args.concurrency} at a time)")
        annotation_transport.live(
            annotation_transport.client(),
            remaining,
            build,
            model=args.model,
            effort=args.reasoning_effort,
            reasoning_location=args.reasoning_location,
            temperature=args.temperature,
            top_p=args.top_p,
            workers=args.concurrency,
            raw=raw,
            on_result=record.checkpoint,
        )

    console.step("Validated and written")
    console.info(f"{record.appended:,} rows appended to {rel(paths['annotations'])}")
    if record.failed:
        console.warn(f"{record.failed} speeches refused; see {rel(paths['failures'])}")

    console.step("Run")
    manifest, written = record.manifest, record.written
    located = written - int(manifest["evidence_invalid"])
    console.table(
        [
            ("run", manifest["run_id"]),
            ("model", manifest["model"]),
            ("reasoning effort", manifest["reasoning_effort"]),
            ("prompt", f"v{manifest['prompt_version']} {manifest['prompt_sha256'][:12]}"),
            ("speeches", f"{len(record.covered):,} of {len(speeches):,} complete"),
            ("occurrences", f"{written:,} of {record.planned_occurrences:,} annotated"),
            ("refused", f"{len(record.outstanding)} speeches"),
            ("evidence located", f"{located:,} of {written:,}"),
            ("of those relocated", f"{manifest['evidence_relocated']:,}"),
            ("requests", f"{manifest['requests']['sent']:,} sent over "
             f"{len(manifest['passes'])} pass(es)"),
            ("tokens", json.dumps(manifest["usage"])),
            ("status", manifest["status"]),
        ]
    )
    if manifest["status"] == "complete":
        console.info(
            f"commit {rel(directory)}, then put {args.run_id} in {rel(CURRENT_RUN)} to publish it"
        )
    else:
        console.info(f"resume with --run-id {args.run_id} and the same model settings")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-id", required=True, help="e.g. 2026-09-05-qwen-pilot")
    parser.add_argument(
        "--model",
        required=True,
        help="exact served model id, recorded verbatim in every row and the manifest",
    )
    parser.add_argument(
        "--reasoning-effort",
        required=True,
        choices=("low", "medium", "high", "xhigh", "max"),
        help="model-specific requested level; no implicit default",
    )
    parser.add_argument(
        "--reasoning-location",
        required=True,
        choices=("request", "chat_template_kwargs", "enable_thinking"),
        help="where this model's template reads reasoning_effort",
    )
    parser.add_argument("--limit", type=int, help="pilot: the first N genocide-bearing speeches")
    parser.add_argument("--batch-plan", type=Path, help="immutable speech assignment plan")
    parser.add_argument("--batch-index", type=int, help="zero-based batch index")
    parser.add_argument(
        "--smoke",
        action="store_true",
        help="write under data/interim/model_annotation_smoke; requires --limit",
    )
    parser.add_argument(
        "--retry-failures", action="store_true", help="re-ask only previously refused speeches"
    )
    parser.add_argument("--concurrency", type=int, default=4, help="requests in flight")
    parser.add_argument("--temperature", type=float, required=True, help="sampling temperature")
    parser.add_argument("--top-p", type=float, required=True, help="nucleus-sampling probability")
    parser.add_argument(
        "--batch",
        action="store_true",
        help="submit through Mistral's Batch API (50%% off; requires MISTRAL_BASE_URL)",
    )
    parser.add_argument(
        "--poll",
        nargs="?",
        const="auto",
        default=None,
        metavar="JOB_ID",
        help="poll/collect an existing Mistral batch job (default: latest batch_id in manifest)",
    )
    parser.add_argument(
        "--no-wait",
        action="store_true",
        help="return after submitting (or checking) a Mistral batch job",
    )
    parser.add_argument(
        "--poll-interval",
        type=float,
        default=15.0,
        help="seconds between Mistral batch job status polls (default: 15)",
    )
    run(parser.parse_args())


if __name__ == "__main__":
    console.main(main)
