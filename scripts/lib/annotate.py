"""The provider-independent population and run record for annotation step 14.

Both selected instruments now pass through `14_llm_annotate.py`, so they share
this enumeration, output ceiling, manifest and refusal by construction. The
historical hosted implementations remain in git history; their committed runs
are still accepted by the readers.

A module and not a base class. There is one enumeration and one manifest shape,
not a family of provider implementations, and nothing here imports the optional
OpenAI protocol client.

**Counting requests.** The manifest's `requests` block describes *effort*, and
the review found it describing intention instead (§4.5, item 1). The Gemini run
recorded 7,966 requests submitted over a corpus of 3,273 speeches: each pass
added the number of speeches it *meant* to ask about, whether or not the batch
quota let it create a single job, and one refused outright still added 73. Its
`returned: 4,474` counted every answer downloaded, so a `--poll` that re-read
three jobs counted 1,200 answers a second time. Both are counted here at the
moment the work happens — a request when a job is created or a live call is
sent, a return when a `custom_id` is answered for the first time in this run —
and every pass is recorded in `passes` with its mode, so a manifest says what
was done rather than what was attempted.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, Final

from . import artifacts, console, frames, lexicon, llm, model_runs
from . import occurrences as occurrences_lib
from .paths import ROOT, SPEECHES_NORM

#: The one term the model-assisted layer covers; named in `lib.model_runs`.
TERM: Final = model_runs.TERM

#: Columns a run needs. The normalised frame is 99 columns and 389 MB of text;
#: reading all of it to use eight of them is a minute of nothing.
COLUMNS: Final = [
    "filename",
    "body_start",
    "text",
    "date",
    "meeting_symbol",
    "country_org",
    "agenda_item_manual",
    "participanttype",
]

#: A generous ceiling on one speech's answer, as `base + per_occurrence * n`.
#:
#: Reasoning tokens count against this, so the bound has to cover the thinking
#: as well as the JSON, and the review (§4.5, item 9) found the old
#: `12,000 + 1,200 * n` under-provisioning long speeches: one Gemini speech with
#: three occurrences was truncated at 15,600 tokens and lost, and another with
#: two came within 271 tokens of its own ceiling.
#:
#: The run's own arithmetic says why the per-occurrence term was the wrong place
#: to fix that. Over the 3,273 answers Gemini returned, thinking plus output
#: fits `1,288 + 651 * n` with a residual reaching 12,939 tokens on a single
#: speech: how long the thinking runs is a property of how hard the passage is,
#: not of how many occurrences it holds. So the *base* absorbs the spread — the
#: largest total observed was 18,781 tokens, and 32,000 clears it by the whole
#: width of that residual — while the per-occurrence term stays at 1,200, which
#: is already seven times the 154 output tokens an occurrence's JSON costs.
#:
#: A ceiling is a cap and not a reservation: tokens a model does not generate
#: cost nothing, so the headroom is free, and a truncated answer costs a whole
#: speech. Step 14 holds the result under the served context window.
BASE_OUTPUT_TOKENS: Final = 32_000
PER_OCCURRENCE_TOKENS: Final = 1_200


@dataclass(frozen=True)
class Speech:
    """One speech in scope, with everything a request and its rows need."""

    filename: str
    custom_id: str
    body: str
    meta: dict[str, object]
    occurrences: list[occurrences_lib.Occurrence]


@dataclass
class Outcome:
    """What one pass returned, before anything is written.

    `requests` counts what was actually sent — one per line of a batch file that
    became a job, one per live call — and not what the pass set out to send. A
    chunk the quota refused creates no job and sends nothing, and the manifest
    must not say otherwise.
    """

    responses: dict[str, dict[str, object]] = field(default_factory=dict)
    failures: list[dict[str, object]] = field(default_factory=list)
    requests: int = 0


Builder = Callable[[Speech], llm.SpeechRequest]


def gather(limit: int | None) -> tuple[list[Speech], list[Speech], int]:
    """Every genocide-bearing speech, in corpus order, with its occurrences.

    Returns the whole enumeration and the slice this run is asking about. The
    two differ only under `--limit`, and both are needed: the scope says what to
    ask, while the resume check has to see every occurrence the corpus has, or a
    pilot re-run would read rows from a fuller run as evidence that the corpus
    had moved.
    """
    speeches = frames.read(SPEECHES_NORM, columns=COLUMNS)
    bodies = frames.body(speeches)
    lex = lexicon.load()
    console.info(f"lexicon version {lex.version} ({lex.updated})")

    found = occurrences_lib.enumerate_term(speeches, bodies, lex.terms[TERM])
    grouped: dict[object, list[occurrences_lib.Occurrence]] = {}
    for occurrence in found:
        grouped.setdefault(occurrence.index, []).append(occurrence)
    console.info(f"{len(found):,} occurrences in {len(grouped):,} speeches")

    # The committed counts, which 03 holds the corpus to. A run that enumerates
    # anything else is annotating a different corpus, and its rows could not be
    # joined to the published counts. Only `--limit` may leave this unmet, and
    # the manifest records the limit that did.
    if limit is None and (
        problems := model_runs.population_problems(
            (occurrence.filename for occurrence in found), len(found)
        )
    ):
        raise console.Refusal(
            "The enumeration does not reproduce the committed counts",
            [*problems, "run 03 and read docs/VALIDATION.md before spending a GPU hour"],
        )

    everything = []
    for index, items in grouped.items():
        row = speeches.loc[index]
        filename = str(row["filename"])
        everything.append(
            Speech(
                filename=filename,
                custom_id=filename.removesuffix(".txt"),
                body=str(bodies.loc[index]),
                meta={column: row[column] for column in COLUMNS if column != "text"},
                occurrences=items,
            )
        )
    scope = everything
    if limit is not None:
        scope = everything[:limit]
        console.warn(f"--limit {limit}: {len(scope):,} speeches, a pilot and not the corpus")
    return everything, scope, lex.version


def output_ceiling(speech: Speech, maximum: int) -> int:
    """The output ceiling for one speech, under the server's own hard limit."""
    return min(maximum, BASE_OUTPUT_TOKENS + PER_OCCURRENCE_TOKENS * len(speech.occurrences))


def fresh_returns(responses: Iterable[str], answered: AbstractSet[str]) -> int:
    """How many of this pass's answers are for speeches this run had not answered.

    `answered` is every `custom_id` the run has already dealt with: the speeches
    whose rows are on disk, and the speeches recorded in `failures.jsonl`. Both
    halves are needed, and neither is optional. A speech asked again comes back
    a second time; without the failures a speech that came back unparseable
    would be counted again on every later pass, which is the smaller half of how
    the Gemini manifest reached 4,474 returns over 3,273 requests.
    """
    return sum(1 for identifier in responses if identifier not in answered)


# --- The manifest ------------------------------------------------------------


def read_manifest(path: Path) -> dict[str, object]:
    if not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def recorded_jobs(manifest: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The hosted batch jobs a manifest records, in the order they were submitted.

    A manifest from before `batch_jobs` names its jobs by id alone, sorted, and
    does not say which were collected. Each is then taken as not collected:
    collecting one again changes nothing, and missing one loses paid answers.
    """
    jobs = manifest.get("batch_jobs")
    if isinstance(jobs, list):
        return [dict(job) for job in jobs]
    return [
        {"id": str(identifier), "state": "", "collected": False}
        for identifier in manifest.get("batch_ids") or []
    ]


def write_manifest(
    path: Path,
    previous: dict[str, Any],
    *,
    meta: llm.RunMeta,
    referents_sha256: str,
    mode: str,
    limit: int | None,
    batch_ids: Sequence[str],
    planned_requests: int,
    planned_occurrences: int,
    requests: int,
    returned: int,
    complete: int,
    written: int,
    parse_failures: int,
    evidence_invalid: int,
    evidence_relocated: int,
    usage: dict[str, int],
    runtime: Mapping[str, object] | None = None,
    truncations: int = 0,
    pass_id: str = "",
    source_commit: str | None = None,
    persist: bool = True,
    batch_jobs: Sequence[Mapping[str, Any]] = (),
    answered_by: Mapping[str, int] | None = None,
) -> dict[str, object]:
    """One manifest per run, rewritten atomically after every pass.

    Counts that describe effort — requests sent, answers returned, tokens — add
    to what a previous pass recorded, because a resumed run did that work too.
    Counts that describe the artefact — occurrences written, speeches complete,
    parse failures still outstanding — are measured from the files on disk, so
    they cannot drift from what the run actually contains.

    `requests` is what this pass *sent*, counted by the caller at job creation
    or at the live call, and `returned` what it answered for the first time,
    from :func:`fresh_returns`. The old counters took both from the size of the
    pass's intention, before any of it happened; these two are the only numbers
    in the block a reader can hold the bill against.

    `passes` records one row per pass — when, in which mode, how much was sent,
    how much came back new and how much was a re-download — so the manifest says
    how a run was assembled and not only what it ended at. The Gemini run took
    six passes under a full batch quota, and nothing in its manifest said so.

    `batch_jobs` is every hosted job with its state, and `answered_by` counts
    this pass's answers by the model name the server returned; both are absent
    from a run that has none.

    The three provenance versions — `prompt_version`, `referents_version` and
    `lexicon_version` — are written here and nowhere else, from the `RunMeta`
    each step assembles from its own arguments. Which list was in front of the
    model is not a property of the provider, so recording it twice, once per
    step, is exactly the drift this module exists to prevent: the digest beside
    each of them says *which* file, and the version says *which state of it*,
    and 15 refuses a run whose two disagree.
    """
    recorded_requests, recorded_usage = previous.get("requests"), previous.get("usage")
    before: dict[str, Any] = recorded_requests if isinstance(recorded_requests, dict) else {}
    tokens: dict[str, Any] = recorded_usage if isinstance(recorded_usage, dict) else {}
    now = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    done = planned_requests > 0 and complete >= planned_requests
    history = [dict(entry) for entry in previous.get("passes") or [] if isinstance(entry, dict)]
    pass_entry: dict[str, object] = {
        "at": now,
        "mode": mode,
        "requests": int(requests),
        "returned": int(returned),
    }
    if pass_id:
        pass_entry["pass_id"] = pass_id
    if pass_id and history and history[-1].get("pass_id") == pass_id:
        # A live vLLM pass checkpoints after every response. Keep one history
        # row per scheduler invocation while making every counter durable.
        earlier = history[-1]
        pass_entry["requests"] = int(earlier.get("requests", 0)) + int(requests)
        pass_entry["returned"] = int(earlier.get("returned", 0)) + int(returned)
        history[-1] = pass_entry
    else:
        history.append(pass_entry)
    manifest = {
        "run_id": meta.run_id,
        "term": meta.term,
        "model": meta.model,
        "reasoning_effort": meta.reasoning_effort,
        "prompt_version": meta.prompt_version,
        "prompt_sha256": meta.prompt_sha256,
        "referents_sha256": referents_sha256,
        "referents_version": meta.referents_version,
        "lexicon_version": meta.lexicon_version,
        "schema_version": llm.SCHEMA_VERSION,
        "mode": mode,
        "limit": limit,
        "created": previous.get("created", now),
        "completed": now if done else None,
        "git_commit": source_commit if source_commit is not None else artifacts.git_commit(ROOT),
        # In submission order, which a sort by id would lose.
        "batch_ids": list(dict.fromkeys([*(previous.get("batch_ids") or []), *batch_ids])),
        "requests": {
            "planned": planned_requests,
            "sent": int(before.get("sent", 0)) + int(requests),
            "returned": int(before.get("returned", 0)) + int(returned),
            "complete": complete,
        },
        "passes": history,
        "occurrences": {"planned": planned_occurrences, "written": written},
        "parse_failures": parse_failures,
        "truncation_count": int(previous.get("truncation_count", 0)) + int(truncations),
        "evidence_invalid": evidence_invalid,
        "evidence_relocated": evidence_relocated,
        "usage": {key: int(tokens.get(key, 0)) + value for key, value in usage.items()},
        # Null, always, unless a price table is recorded beside the run. Tokens
        # are reported by both APIs; prices are not, and a number written here
        # from a pricing page would be a figure in a research manifest that
        # nothing in this repository produced. docs/VALIDATION.md §7 carries the
        # open check that owes it.
        "cost_usd": None,
        "status": "complete" if done else "in_progress",
    }
    if runtime is not None:
        manifest["runtime"] = dict(runtime)
    if batch_jobs:
        manifest["batch_jobs"] = [dict(job) for job in batch_jobs]
    # Only a hosted run has this. Its provider pins no revision, so the names
    # the server put on its answers are the one trace of what gave them.
    names = Counter(previous.get("answered_by") or {}) + Counter(answered_by or {})
    if names:
        manifest["answered_by"] = dict(sorted(names.items()))
    if persist:
        artifacts.atomic_write_json(path, manifest, indent=1)
    return manifest


def refuse_mismatch(previous: dict[str, object], run_id: str, model: str, digest: str) -> None:
    """A run is one prompt and one model. A change to either is a new run id."""
    if previous.get("status") == "complete":
        raise console.Refusal(
            f"Run {run_id} is already complete",
            ["its manifest says so; publishing a second reading needs a new --run-id"],
        )
    if previous and str(previous.get("model")) != model:
        raise console.Refusal(
            f"Run {run_id} was started with model {previous.get('model')}",
            [f"--model {model} would mix two models in one file; use a new --run-id"],
        )
    if previous and str(previous.get("prompt_sha256")) != digest:
        raise console.Refusal(
            f"Run {run_id} was started with a different prompt",
            [
                f"manifest {str(previous.get('prompt_sha256'))[:12]}..., file {digest[:12]}...",
                "a changed prompt is a new prompt version and a new --run-id",
            ],
        )
