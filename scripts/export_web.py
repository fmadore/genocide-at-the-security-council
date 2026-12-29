"""Assemble the dashboard's payload from the analysis artefacts.

Unnumbered on purpose: this is not a step in the analysis, it is the seam
between the analysis and the application. The numbered scripts each answer a
question and write their answer to `data/derived/`, where it can be read,
diffed and archived independently of whether a web application exists. This
copies the parts the dashboard actually loads into `web/static/data/` and
writes a manifest of what it took.

    derived/series/*.json          → static/data/series/
    derived/lexical/*.json         → static/data/lexical/
    derived/kwic/*.json            → static/data/kwic/
    derived/countries/*.json       → static/data/countries/
    derived/speaker_keyness/*.json → static/data/countries/
    derived/usage/*.json           → static/data/usage/  (+ referents.json, cut here)
    derived/frames/frames.json     → static/data/frames/
    derived/actor_year/            → static/data/actor_year/
    derived/semantic/              → static/data/semantic/
    derived/institutional/         → static/data/institutional/

`09_export_speeches.py` is the one exception and writes its 425 MB straight to
`web/static/data/speeches/`. Copying that twice to preserve a symmetry nobody
benefits from would cost a gigabyte of disk.

The payload is held to a size budget, in total and file by file, before the
manifest marks it complete; see `TOTAL_BUDGET` and `FILE_BUDGETS`.

Usage:
    python scripts/export_web.py
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from fnmatch import fnmatch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from lib import artifacts, console, contract, semantic_release
from lib.paths import (
    ACTOR_YEAR,
    CONTRACT,
    COUNTRIES,
    FRAMES,
    INSTITUTIONAL,
    KWIC,
    LEXICAL,
    ROOT,
    SEMANTIC,
    SEMANTIC_PIN,
    SERIES,
    SPEAKER_KEYNESS,
    SPEECHES_FLAGGED,
    USAGE,
    WEB_DATA,
    ensure_dirs,
    rel,
)

#: (source directories, destination name, the step that produces them).
#:
#: Several sources may share one destination, and `countries/` does: 11 writes
#: the rates and 12 the per-speaker keyness. They are separate directories under
#: `data/derived/` because `atomic_directory` owns whatever it swaps, and they
#: are one directory here because that is the shape the dashboard reads.
PARTS = [
    ((SERIES,), "series", "04_series.py"),
    ((LEXICAL,), "lexical", "05_lexical.py"),
    ((KWIC,), "kwic", "08_kwic.py"),
    ((COUNTRIES, SPEAKER_KEYNESS), "countries", "11_countries.py + 12_speaker_keyness.py"),
    # 15 aggregates a committed model run. Unlike every other part here, its
    # input is not the corpus alone: `model_annotations/` is a versioned input
    # the deploy reads and can never regenerate, which is why the workflow now
    # keys its cache on that directory too.
    ((USAGE,), "usage", "15_usage.py"),
    ((FRAMES,), "frames", "17_frames.py"),
    ((ACTOR_YEAR,), "actor_year", "20_actor_year.py"),
    ((SEMANTIC,), "semantic", "21_semantic_map.py"),
    ((INSTITUTIONAL,), "institutional", "22_institutional.py"),
]

#: Written by 09, not copied. Listed so the manifest describes the whole payload
#: rather than only the part this script moved.
IN_PLACE = [
    ("speeches", "09_export_speeches.py"),
    ("meetings.json", "09_export_speeches.py"),
    ("scopes.json", "09_export_speeches.py"),
]

#: Files a step writes beside what the dashboard reads, left out of the payload.
#: 17's per-occurrence assignments are fetched by no view and offered as no
#: download, and every visitor's deploy would carry their 1.4 MB. They stay in
#: `data/derived/frames/`, and so in the derived tables a release deposits, for
#: anyone checking the frames table row by row.
NOT_SHIPPED: dict[str, tuple[str, ...]] = {"frames": ("occurrences.json",)}

#: The referent filter's whole need from 15's rows: the referent of each
#: occurrence the run placed on one, keyed by line id. The concordance and the
#: reader read this rather than `usage/occurrences.json`, which carries every
#: label, rationale and quotation and is twenty-five times the size; the usage
#: view's drill-down still reads that file, so it ships too.
PLACEMENTS = "referents.json"

#: Keys of 15's provenance carried into the placements' own, so the map says
#: which run and which lists its labels come from without a second fetch.
PLACEMENT_META = ("lexicon_version", "run_id", "referents_version")

#: What the whole payload may weigh on disk. The deploy's limit is GitHub Pages'
#: 1 GB for the built site, and a payload that grows by a few megabytes a change
#: is noticed by nobody until it is a problem; a ceiling makes each such change
#: argue for itself in a diff. Measured at 329 MB on 9 October 2026 (214 MB as
#: served gzipped); the headroom is for a few more terms and a fuller model run,
#: not for a file nobody reads.
TOTAL_BUDGET = 400_000_000

#: What one file may weigh, by its path in the payload; the first pattern a path
#: matches sets its ceiling. A reader's browser fetches each of these whole, so a
#: file that doubles is a page that loads twice as slowly, whatever the total.
#: Each ceiling is the largest file under its pattern on 9 October 2026, in the
#: comment beside it, with about a third again of headroom. The last line is the
#: ceiling for anything not listed, kept small so a new large file arrives with a
#: line of its own.
FILE_BUDGETS: list[tuple[str, int]] = [
    ("speeches/*.json.gz", 250_000),  # 180,533: S/PV.8514, gzipped
    ("kwic/*.json", 14_500_000),  # 10,757,221: impunity
    ("semantic/neighbours/*", 250_000),  # 187,240
    ("semantic/*", 12_000_000),  # 8,934,933: map.json
    # One of each per published run; a page fetches the run its reader chose.
    ("usage/*occurrences.json", 13_250_000),  # 9,961,000: Mistral 5 Flash's rows
    ("usage/*referents.json", 375_000),  # 272,900
    ("usage/*usage.json", 1_050_000),  # 771,000
    ("actor_year/*", 6_250_000),  # 4,594,895: actor_year.csv
    ("meetings.json", 4_250_000),  # 3,144,792
    ("countries/*", 3_000_000),  # 2,242,639: speaker_keyness.json
    ("series/*", 1_250_000),  # 904,475: monthly.json
    ("lexical/*", 250_000),  # 183,207: collocates_sliced.json
    ("frames/*", 175_000),  # 127,658: frames.json
    ("institutional/*", 250_000),
    ("*", 100_000),  # 55,917: scopes.json
]


def copy_part(sources: Sequence[Path], name: str, *, root: Path | None = None) -> dict[str, object]:
    """Atomically mirror one or more directories into one payload directory.

    Every source is copied into the same staging directory and swapped in once.
    Copying them one at a time would mean one `atomic_directory` per source, and
    the second swap would delete what the first had just published — which is
    the fault this grouping exists to make unrepresentable, one level up from
    where it originally bit.
    """
    destination = (root or WEB_DATA) / name
    if name == "semantic":
        # The one part with rules of its own, all in `lib.semantic_release`: an
        # explicit waiting state when no map exists, and otherwise a map that
        # must describe this corpus, by its bytes or by what the pin vouches for.
        source = sources[0]
        if not source.exists() or semantic_release.pending(semantic_release.load_pin(SEMANTIC_PIN)):
            with artifacts.atomic_directory(destination) as staged:
                semantic_release.write_pending(staged)
            return artifacts.describe_tree(destination)
        semantic_release.check_against_pin(source, SPEECHES_FLAGGED, SEMANTIC_PIN)
    for source in sources:
        if not source.exists():
            console.fail(f"{rel(source)} is missing — run the step that writes it first")
    with artifacts.atomic_directory(destination) as staged:
        for source in sources:
            shutil.copytree(
                source,
                staged,
                dirs_exist_ok=True,
                ignore=shutil.ignore_patterns(*NOT_SHIPPED.get(name, ())),
            )
        if name == "usage":
            # One map a run: the filter follows the model the reader has chosen.
            for rows in sorted(sources[0].rglob("occurrences.json")):
                folder = staged / rows.parent.relative_to(sources[0])
                artifacts.atomic_write_json(folder / PLACEMENTS, placements(rows))
        if name == "semantic":
            # The geometry is the release's; the colours are this corpus's.
            display = semantic_release.rebind(
                staged, SPEECHES_FLAGGED, semantic_release.pinned_exclusions(SEMANTIC_PIN)
            )
            console.info(
                f"semantic   display attributes re-derived from the corpus: "
                f"{display['points_changed']:,} points differ from the release"
            )
    return artifacts.describe_tree(destination)


def placements(source: Path) -> dict[str, object]:
    """The occurrence → referent map, with provenance naming the rows it was cut from.

    An occurrence the run left unplaced is not in the map, which is what makes a
    referent filter keep none of them. `runs` is copied from the `usage.json`
    beside the rows, so a view that filters by referent can offer the other
    models without fetching the aggregate.
    """
    document = artifacts.read_json(source)
    if not isinstance(document, dict):
        console.fail(f"{rel(source)} is not an object")
    rows, origin = document["occurrences"], document["meta"]
    aggregate = artifacts.read_json(source.with_name("usage.json"))
    return {
        "meta": artifacts.provenance(
            ROOT,
            "export_web.py",
            inputs=[source, source.with_name("usage.json")],
            extra={key: origin[key] for key in PLACEMENT_META if key in origin},
        ),
        "runs": aggregate["runs"],  # type: ignore[index]
        "placements": {row["id"]: row["referent"] for row in rows if row["referent"]},
    }


def check_budget(root: Path) -> None:
    """Refuse a payload heavier than its budget, in total or in any one file."""
    weight, over = 0, []
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        relative = path.relative_to(root).as_posix()
        size = path.stat().st_size
        weight += size
        pattern, ceiling = next(
            ((pattern, ceiling) for pattern, ceiling in FILE_BUDGETS if fnmatch(relative, pattern)),
            ("no pattern", 0),
        )
        if size > ceiling:
            over.append(
                f"{relative} is {size:,} bytes, over the {ceiling:,} allowed for {pattern}"
            )
    if weight > TOTAL_BUDGET:
        over.insert(0, f"the payload is {weight:,} bytes, over the {TOTAL_BUDGET:,} allowed in all")
    if over:
        console.fail(
            "the payload is over its size budget",
            [
                *over[:20],
                *([f"... and {len(over) - 20} more"] if len(over) > 20 else []),
                "If the growth is meant, raise the budget in export_web.py and say why "
                "in the commit; if it is not, find what grew.",
            ],
        )
    console.info(
        f"{weight / 1e6:,.0f} MB of a {TOTAL_BUDGET / 1e6:,.0f} MB budget, and no file over its own"
    )


def count(value: object) -> int:
    """A file or byte count out of a described tree, which types its values loosely."""
    if not isinstance(value, int):
        raise TypeError(f"expected a count, found {value!r}")
    return value


def measure(path: Path) -> dict[str, object]:
    if not path.exists():
        return {"files": 0, "bytes": 0, "sha256": None}
    return artifacts.describe_tree(path)


def check_contract(root: Path | None = None) -> None:
    """Refuse to publish a payload the dashboard was not written for.

    The seam is the honest place for this. Everything upstream asserts its own
    output against its own inputs; nothing asserted that the shape reaching the
    application is the shape the application reads, because that contract lived
    in three hand-kept copies across two languages. It now lives in
    `tests/contract/payload.json`, and this is where it is enforced — on real
    data, on every build, including the one GitHub Pages publishes from.

    What it catches is a field renamed, moved or no longer written. It does not
    check ranges, alignment or any of the substantive refusals
    `web/src/lib/data.ts` makes at the fetch boundary; those belong there, where
    a reader can be told why a figure will not be drawn.
    """
    if not CONTRACT.exists():
        console.fail(
            f"{rel(CONTRACT)} is missing — the payload has no declared shape to be checked "
            f"against. Regenerate it with `python scripts/export_web.py --update-contract`."
        )
    promised = json.loads(CONTRACT.read_text(encoding="utf-8"))
    problems, absent = contract.check(root or WEB_DATA, promised)
    if absent:
        # Not a warning. The contract is the list of artefacts the dashboard
        # loads, so a payload missing one is a payload a view cannot render —
        # and a warning is exactly what let 19 artefacts ship as though they
        # were 20, with the actor view's keyness figure fetching a file that
        # was not there.
        console.fail(
            "the payload is missing artefacts the contract declares",
            [f"{name} — run the step that writes it, then export again" for name in sorted(absent)],
        )
    if problems:
        console.fail(
            f"the payload no longer matches {rel(CONTRACT)}",
            [
                *problems[:20],
                *(
                    [f"... and {len(problems) - 20} more"]
                    if len(problems) > 20
                    else []
                ),
                "If the change is intended, re-run with --update-contract and review the diff.",
            ],
        )
    console.info(f"{len(promised) - len(absent)} artefacts match {rel(CONTRACT)}")


def check_no_aggregates(root: Path | None = None) -> None:
    """Refuse a payload that publishes a measure summed over several terms.

    R7's rule, enforced where every other payload-wide rule is enforced rather
    than left to a reviewer noticing a familiar-looking key. The shape check
    above would pass a revived `registers` block without complaint — it is a
    well-formed object, and the contract deliberately treats a lexicon-keyed
    collection as opaque so that adding a term is not a breaking change. This is
    the check that reads what is in it.

    A population is not an aggregate and is not caught: R8's genocide-free
    corpus and R9's reading sets select speeches with a predicate over several
    terms and count each speech once. See `contract.roll_ups`.
    """
    found = contract.aggregates(root or WEB_DATA)
    if found:
        console.fail(
            "the payload carries a measure summed over more than one term",
            [
                *found[:20],
                *([f"... and {len(found) - 20} more"] if len(found) > 20 else []),
                "The site publishes one measure per term and the reader composes the "
                "group — see item R7 in docs/PLAN.md.",
            ],
        )
    console.info("no measure in the payload sums over more than one term")


def update_contract() -> None:
    """Rewrite the declared shape from the payload that is actually there.

    Deliberately a separate, explicit run rather than something the export does
    when it notices a mismatch. A contract a script rewrites to match whatever
    it just produced asserts nothing; the change has to arrive as a diff a
    person reads.
    """
    shapes = contract.payload_skeleton(WEB_DATA)
    missing = [name for name in [*contract.TRACKED, contract.SPEECH_SAMPLE] if name not in shapes]
    if missing:
        console.fail(
            "refusing to declare a shape for a payload that is not fully built",
            [f"{name} is absent" for name in missing],
        )
    artifacts.atomic_write_text(
        CONTRACT, json.dumps(shapes, ensure_ascii=False, indent=1, sort_keys=True) + "\n"
    )
    console.info(f"wrote {rel(CONTRACT)}  ({len(shapes)} artefacts) — review the diff")


def link_or_copy(source: str, destination: str) -> str:
    """Hard-link a file into staging, or copy it where links are refused.

    The staging directory sits beside `WEB_DATA` (`atomic_directory` makes it
    there), so a link is one more name for the same bytes rather than a second
    copy of them: the 9,919 meeting records, about 197 MB, cost nothing to
    stage. Nothing here writes into a staged file, and the old directory's
    names are removed after the swap, so the bytes are never shared by two
    live payloads. A file system without links (or a link across devices)
    falls back to the copy it always made.
    """
    try:
        os.link(source, destination)
    except OSError:
        shutil.copy2(source, destination)
    return destination


def run(release: str | None = None) -> None:
    ensure_dirs()
    with artifacts.atomic_directory(WEB_DATA) as staged:
        # 09 owns these artifacts. Stage them in the candidate release before
        # validation; no live directory is changed until the entire candidate passes.
        for name, _ in IN_PLACE:
            source = WEB_DATA / name
            if not source.exists():
                console.fail(f"{rel(source)} is missing; run 09_export_speeches.py")
            if source.is_dir():
                shutil.copytree(source, staged / name, copy_function=link_or_copy)
            else:
                link_or_copy(str(source), str(staged / name))
        assemble(staged, release)


def assemble(destination: Path, release: str | None = None) -> None:
    # `parts` gets its own name and its own type. Built inside an untyped
    # `dict[str, object]`, every write to it needed a `type: ignore[index]`,
    # which silences the checker by asserting something the code did not know.
    parts: dict[str, dict[str, object]] = {}
    # Stamped when the export starts, as it always was: the manifest says when
    # the payload was made, and the copy below can take minutes.
    generated = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    total_files = total_bytes = 0

    console.step("Copying analysis artefacts into the payload")
    for sources, name, producer in PARTS:
        measured = copy_part(sources, name, root=destination)
        files, size = count(measured["files"]), count(measured["bytes"])
        parts[name] = {**measured, "produced_by": producer}
        total_files += files
        total_bytes += size
        console.info(f"{name:10s} {files:>6,} files  {size / 1e6:>7.1f} MB  (from {producer})")

    console.step("Measuring what 09 wrote in place")
    for name, producer in IN_PLACE:
        measured = measure(destination / name)
        files, size = count(measured["files"]), count(measured["bytes"])
        if not files:
            console.warn(f"{name} is missing — run {producer}; the reader view will 404")
        parts[name] = {**measured, "produced_by": producer}
        total_files += files
        total_bytes += size
        console.info(f"{name:10s} {files:>6,} files  {size / 1e6:>7.1f} MB  (from {producer})")

    # Before the manifest, not after: the manifest is what marks a payload
    # complete, and a payload the dashboard cannot read is not one.
    console.step("Checking the payload against the shape the dashboard reads")
    check_contract(destination)
    check_no_aggregates(destination)
    check_budget(destination)

    manifest = {
        "generated": generated,
        "git_commit": artifacts.git_commit(ROOT),
        "parts": parts,
        "files": total_files,
        "bytes": total_bytes,
    }
    if release:
        # The footer shows it first (`web/src/lib/build.ts`): the site built for
        # a release says which one it is (docs/RELEASING.md).
        manifest["release"] = release
    artifacts.atomic_write_json(destination / "manifest.json", manifest, indent=1)
    console.step("Done")
    console.info(f"{total_files:,} files, {total_bytes / 1e6:.0f} MB in {rel(WEB_DATA)}")
    console.info(f"wrote {rel(WEB_DATA / 'manifest.json')}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="verify existing payload shapes and manifest hashes without writing")
    mode.add_argument(
        "--update-contract",
        action="store_true",
        help=(
            "rewrite tests/contract/payload.json from the payload that is already built, "
            "instead of exporting. Use when a shape change is intended, and read the diff."
        ),
    )
    parser.add_argument(
        "--release",
        metavar="TAG",
        help="stamp the payload manifest with a release tag such as v0.1.0, for the site footer",
    )
    args = parser.parse_args()
    if args.release and not re.fullmatch(r"v\d+\.\d+(?:\.\d+)?", args.release):
        console.fail(f"{args.release!r} is not a release tag such as v0.1.0")
    if args.release and (args.check or args.update_contract):
        console.fail("--release stamps an export; it does not combine with --check or --update-contract")
    if args.check:
        check_contract()
        check_no_aggregates()
        check_budget(WEB_DATA)
        manifest = json.loads((WEB_DATA / "manifest.json").read_text(encoding="utf-8"))
        for name, described in manifest["parts"].items():
            if name not in {part for _, part, _ in PARTS} | {part for part, _ in IN_PLACE}:
                console.fail(f"unknown payload part {name}")
            actual = measure(WEB_DATA / name)
            if any(actual[key] != described[key] for key in ("files", "bytes", "sha256")):
                console.fail(f"payload manifest disagrees with {name}; rebuild before publishing")
        expected = {part for _, part, _ in PARTS} | {part for part, _ in IN_PLACE}
        if set(manifest["parts"]) != expected:
            console.fail("payload manifest has an incomplete part inventory")
        for key in ("files", "bytes"):
            if manifest[key] != sum(part[key] for part in manifest["parts"].values()):
                console.fail(f"payload manifest {key} total disagrees with its parts")
        return
    if args.update_contract:
        update_contract()
        return
    run(args.release)


if __name__ == "__main__":
    console.main(main)
