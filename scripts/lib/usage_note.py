"""The findings note `15_usage.py` writes: every published model side by side.

One column or one row a model, in the order the site offers them, so that no
model's figures read as the result and another's as the check on it.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Any

from . import model_runs, notes
from .paths import rel

Payload = Mapping[str, Any]

AGREEMENT_HEADERS = ["Field", "n", "Observed", "Kappa"]
SCORED_HEADERS = ["Model", "Field", "n", "Accuracy", "Macro-F1", "Model abstention"]

#: The steps from annotated to assigned, in the order an occurrence passes them.
FUNNEL = (
    ("Annotated", "annotated"),
    ("— verdict `false_positive`", "false_positive"),
    ("— verdict `uncertain`", "uncertain"),
    ("— evidence not located", "evidence_invalid"),
    ("**Eligible**", "eligible"),
    ("— referent `unclear`", "referent_unclear"),
    ("**Assigned**", "assigned"),
    ("Position `unclear`", "position_unclear"),
)


def _share(value: int, of: int) -> str:
    return f"{value / of:.1%}" if of else "—"


def _number(value: object) -> str:
    """A statistic, or an em dash where it is not defined."""
    return "—" if value is None else f"{float(str(value)):.3f}"


def _percent(value: object) -> str:
    return "withheld" if value is None else f"{float(str(value)):.1%}"


def _names(payloads: Sequence[Payload]) -> dict[str, str]:
    return {run["run_id"]: run["label"] for run in payloads[0]["runs"]}


def _runs(payloads: Sequence[Payload]) -> list[str]:
    rows = []
    for payload in payloads:
        model = payload["model"]
        rows.append(
            [
                model["label"] + (" (default)" if payload is payloads[0] else ""),
                f"`{model['run_id']}`",
                f"`{model['id']}`",
                "provider's service, not repeatable exactly"
                if model["hosted"]
                else "pinned weights",
                model["reasoning_effort"],
                f"{model['occurrences_annotated']:,} of {model['occurrences_total']:,}",
                model["run_date"] or "—",
            ]
        )
    return notes.table(
        ["Model", "Run", "Model id", "Served from", "Reasoning effort", "Coverage", "Date"],
        rows,
        "lllllrl",
    )


def _funnel(payloads: Sequence[Payload], funnels: Sequence[Mapping[str, int]]) -> list[str]:
    return notes.table(
        ["Step", *(payload["model"]["label"] for payload in payloads)],
        [
            [
                label,
                *(
                    f"{counts[key]:,} ({_share(counts[key], counts['annotated'])})"
                    for counts in funnels
                ),
            ]
            for label, key in FUNNEL
        ],
        "l" + "r" * len(payloads),
    )


def _referents(payloads: Sequence[Payload]) -> list[str]:
    counts = [
        {row["id"]: int(row["occurrences"]) for row in payload["referents"]}
        for payload in payloads
    ]
    ranked = sorted(counts[0], key=lambda name: (-max(run.get(name, 0) for run in counts), name))
    return notes.table(
        ["Referent", *(payload["model"]["label"] for payload in payloads)],
        [
            [f"`{name}`", *(f"{run.get(name, 0):,}" for run in counts)]
            for name in ranked[:15]
        ],
        "l" + "r" * len(payloads),
    )


def _speakers(payloads: Sequence[Payload]) -> list[str]:
    """The speakers rejecting the characterisation most, by occurrence and by speech."""
    by_run = [{row["actor"]: row for row in payload["position_by_actor"]} for payload in payloads]
    names = sorted(
        {name for run in by_run for name in run},
        key=lambda name: (
            -max(int(run[name]["positions"]["rejects"]) if name in run else 0 for run in by_run),
            name,
        ),
    )

    def cell(row: Mapping[str, Any] | None) -> str:
        if row is None:
            return "—"
        return (
            f"{row['positions']['rejects']:,} in {row['rejecting_speeches']:,} "
            f"({_percent(row['share_rejects'])})"
        )

    return notes.table(
        ["Speaker", *(payload["model"]["label"] for payload in payloads)],
        [[name, *(cell(run.get(name)) for run in by_run)] for name in names[:15]],
        "l" + "r" * len(payloads),
    )


def _agreement(payloads: Sequence[Payload]) -> list[str]:
    block, names = payloads[0]["agreement"], _names(payloads)
    if block["state"] != "computed":
        return ["One model is published, so there is no other to compare it with.", ""]
    lines = [
        "The models were given the same prompt and the same occurrences. Agreement is "
        "counted over what both of a pair reached, on raw labels and with no eligibility "
        "gate: the verdict the gate is cut from is one of the fields being compared.",
        "",
    ]
    rows = []
    for pair in block["pairs"]:
        name = f"{names[pair['left_run_id']]} and {names[pair['right_run_id']]}"
        rows += [
            [
                name,
                f"`{row['field']}`",
                f"{row['n']:,}",
                _number(row["observed"]),
                _number(row["kappa"]),
                f"{row['contested']:,}",
            ]
            for row in pair["fields"]
        ]
        rows.append(
            [
                name,
                "`function` (mean overlap)",
                f"{pair['overlap']:,}",
                _number(pair["function_jaccard"]),
                "—",
                f"{pair['function_contested']:,}",
            ]
        )
    lines += [
        *notes.table(["Models", "Field", "n", "Observed", "Kappa", "Differ"], rows, "llrrrr"),
        "",
    ]
    consensus = block["consensus"]
    if consensus["state"] == "computed":
        lines += [
            f"All {len(consensus['run_ids'])} read **{consensus['unanimous_all']:,} of "
            f"{consensus['overlap']:,}** shared occurrences "
            f"({_share(consensus['unanimous_all'], consensus['overlap'])}) the same on every "
            "field.",
            "",
        ]
    lines += [
        "**Three limits.** The models answered one questionnaire, so they share its "
        "ambiguities. They were trained on overlapping text, so they can be wrong about a "
        "passage in the same way. And a high observed agreement on a lopsided field is "
        "mostly the common answer: read kappa beside it.",
        "",
        "### Each model against itself",
        "",
    ]
    for row in block["retest"]:
        lines.append(
            f"- {names[row['run_id']]}: {row['asked_again']:,} passages were put to it twice "
            f"and {row['identical']:,} answered the same on every field. "
            + (
                "Its agreement with itself is published."
                if row["sufficient"]
                else f"Fewer than {row['minimum']}, so no rate is published."
            )
            + f" The {row['carried']:,} rows carried over from `{row['retest_run_id']}` are "
            "the earlier answers and are not counted."
        )
    asked = {row["run_id"] for row in block["retest"]}
    lines += [
        f"- {label}: never asked twice, so how far it agrees with itself is unknown."
        for run_id, label in names.items()
        if run_id not in asked
    ]
    return [*lines, ""]


def _human(rows: Sequence[Mapping[str, Any]]) -> list[list[object]]:
    return [
        [f"`{row['field']}`", row["n"], _number(row["observed"]), _number(row["kappa"])]
        for row in rows
    ]


def _scored(
    scores: Sequence[Mapping[str, Any]], names: Mapping[str, str]
) -> list[list[object]]:
    out: list[list[object]] = []
    for score in scores:
        name = names[score["run_id"]]
        out += [
            [
                name,
                f"`{row['field']}`",
                row["n"],
                _number(row["accuracy"]),
                _number(row["macro_f1"]),
                _number(row["abstention_rate"]),
            ]
            for row in score["fields"]
        ]
        if score["function_jaccard"] is not None:
            out.append(
                [name, "`function` (mean overlap)", "—", _number(score["function_jaccard"]), "—", "—"]
            )
    return out


def _gold(payloads: Sequence[Payload], prior: Mapping[str, Any]) -> list[str]:
    gold, names = payloads[0]["gold"], _names(payloads)
    lines = [
        f"State: **{gold['state']}**. {gold['sample_size']:,} candidate rows over "
        f"{gold['unique_occurrences']:,} distinct occurrences drawn by "
        f"`13_gold_sample.py`; {gold['double_coded']:,} of them have been coded by both "
        f"coders and {gold['adjudicated']:,} adjudicated rows exist.",
        "",
    ]
    agreement = _human(gold["human_agreement"])
    scored = _scored(gold["model_scores"], names)
    if agreement:
        lines += [
            "### Between the two coders",
            "",
            "Over the occurrences both have coded independently, adjudication ignored: how "
            "far apart the codebook leaves two readers. A kappa of `—` is a field on which "
            "one category was used throughout, where the statistic is not defined.",
            "",
            *notes.table(AGREEMENT_HEADERS, agreement, "lrrr"),
            "",
        ]
    else:
        lines += [
            "No occurrence has been coded by both coders yet, so there is no inter-coder "
            "agreement to report and no model has anything to be scored against. Until then "
            "every figure above is a model's word alone.",
            "",
        ]
    if scored:
        lines += [
            "### The models against the human reference",
            "",
            "The reference is the adjudicated label where one exists and the two coders' "
            "agreed label otherwise; a field they disagree on with no adjudication is left "
            "out rather than resolved by a rule.",
            "",
            *notes.table(SCORED_HEADERS, scored, "llrrrr"),
            "",
        ]
    if prior and (agreement or scored):
        lines += [
            "### Without the passages read before coding",
            "",
            f"{prior['flagged_coded']:,} of the {prior['coded']:,} coded occurrences are "
            "among the passages read against the Qwen run's labels on 10 September 2026, "
            f"before coding began (`{rel(model_runs.PRIOR_REVIEW)}`), so a coder may have "
            "seen a model's answer for them. They stay in the sample, and every figure above "
            "is repeated here without them (docs/EVALUATION_PLAN.md, section 4). The rest "
            "of the gold figures are repeated in the step's manifest, under "
            "`gold_without_prior_review`.",
            "",
        ]
        for headers, rows, align in (
            (AGREEMENT_HEADERS, _human(prior["human_agreement"]), "lrrr"),
            (SCORED_HEADERS, _scored(prior["model_scores"], names), "llrrrr"),
        ):
            if rows:
                lines += [*notes.table(headers, rows, align), ""]
    return lines


def build(
    payloads: Sequence[Payload],
    funnels: Sequence[Mapping[str, int]],
    *,
    synthetic: bool = False,
    prior_review: Mapping[str, Any] | None = None,
) -> str:
    """The note over every published run's payload, the default first.

    `prior_review` is `lib.gold_estimates.without_prior_review`'s block: once
    anything is coded, the note repeats its gold tables without the passages
    read against a model's labels before coding.
    """
    minimum = payloads[0]["minimum_occurrences"]
    prompt = payloads[0]["model"]
    lines = ["# 15 — Usage", ""]
    if synthetic:
        lines += [
            "> **This note describes a fabricated run.** Its manifest declares itself "
            "synthetic, and `tools/synthetic_usage_run.py` invented every label in it from a "
            "hash of an occurrence identifier. The shapes are real and the numbers are not. "
            "Do not cite anything below.",
            "",
        ]
    lines += [
        f"{len(payloads)} model run(s) over every occurrence of `{model_runs.TERM}` in the "
        "corpus, each aggregated the same way into its own artefacts. Nothing here is a "
        "finding about genocide: every number is a count of what a model said one speaker was "
        "doing with one word in one passage. No model is the reference for the others. The "
        "default is the one the site opens on.",
        "",
        "## The runs",
        "",
        *_runs(payloads),
        "",
        f"All were made with prompt v{prompt['prompt_version']}, "
        f"`{str(prompt['prompt_sha256'])[:12]}`.",
        "",
        "## From annotated to assigned",
        "",
        "Two gates, in this order. **Eligible** is the model's verdict `true_positive` "
        "*and* an evidence quotation that could be located around the match: a label attached "
        "to a quotation nobody can find in the speech is not evidence about the speech. "
        "**Assigned** is eligible *and* a referent that names something — everything except "
        "`unclear` and `not_applicable`. `other` counts as assigned, because the model has "
        "said the passage is about something the controlled list does not hold yet. Shares "
        "are of each model's own annotated occurrences.",
        "",
        *_funnel(payloads, funnels),
        "",
        "## What the word is used about",
        "",
        *_referents(payloads),
        "",
        "## Who rejects the word",
        "",
        "Occurrences rejecting the characterisation, the distinct speeches they are in, and "
        "the share of the speaker's eligible occurrences they make up. The two counts rank "
        "speakers differently: one speech that rejects the word nine times is nine in the "
        f"first and one in the second. A share is withheld below {minimum} eligible "
        "occurrences; counts are written at every denominator.",
        "",
        *_speakers(payloads),
        "",
        "## How far the models agree",
        "",
        *_agreement(payloads),
        "## The gold sample",
        "",
        *_gold(payloads, prior_review or {}),
        "## What these artefacts may and may not be read as",
        "",
        "- **These are labels, not findings.** Every row records what a model said a speaker "
        "was doing with a word. The Council's own disagreements about whether an event was "
        "genocide are the object of study, and nothing here adjudicates them.",
        "- **Agreement is not accuracy.** It is one questionnaire answered several times. The "
        "gold sample is the only calibration; until it is coded, accuracy is unmeasured.",
        "- **Read the denominator.** `share_rejects` is a share of that speaker's own "
        "eligible occurrences, never of the Council's.",
        "- **A blank cell is not a zero.** The matrix is sparse; an absent (speaker, referent) "
        "pair had no assigned occurrence, and a withheld share is `null` rather than absent.",
        "- **A diffusion curve counts speakers, not states.** Only delegations that spoke can "
        "appear on it: absence is not refusal.",
        "",
    ]
    return "\n".join(lines)
