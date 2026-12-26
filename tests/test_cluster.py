"""The cluster scripts, checked without a cluster.

These are shell files that run unattended on a batch node hours after they were
submitted, where a mistake shows up as a wasted reservation and an empty log.
The checks here are the ones that would otherwise be discovered that way: a job
that writes its log somewhere nobody looks, a submit script that forgot to
activate the venv, a documented command that does not exist.

They also pin the two invariants the pipeline depends on — that 06 runs before
07, and that 07 stays out of the release path.
"""

from __future__ import annotations

import argparse
import importlib
import re
from pathlib import Path

import pandas as pd
import pytest
import yaml
from conftest import make_speeches

ROOT = Path(__file__).resolve().parents[1]
CLUSTER = ROOT / "scripts" / "cluster"

SCRIPTS = sorted(CLUSTER.glob("*.sh"))
#: Sourced by the others, so it must not exit on their behalf.
SOURCED = {"env.sh"}
#: Run on the user's own machine, not on the cluster.
LOCAL = {"fetch_results.sh", "push_code.sh"}
SUBMIT = [
    p
    for p in SCRIPTS
    if p.name.startswith("submit_") or p.name in {"smoke.sh", "serve_annotation.sh"}
]


def read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def test_there_are_cluster_scripts() -> None:
    assert SCRIPTS, "scripts/cluster/ should not be empty"


@pytest.mark.parametrize("path", SCRIPTS, ids=lambda p: p.name)
def test_every_script_has_a_shebang(path: Path) -> None:
    assert read(path).startswith("#!/usr/bin/env bash")


def code(path: Path) -> str:
    """The script minus its comments, so prose about `set -e` is not mistaken
    for the thing itself."""
    return "\n".join(
        line for line in read(path).splitlines() if not line.lstrip().startswith("#")
    )


@pytest.mark.parametrize("path", SCRIPTS, ids=lambda p: p.name)
def test_scripts_fail_fast(path: Path) -> None:
    """Except env.sh: it is sourced, and `set -e` there would arm the caller."""
    if path.name in SOURCED:
        assert "set -euo pipefail" not in code(path)
    else:
        assert "set -euo pipefail" in code(path)


@pytest.mark.parametrize("path", SCRIPTS, ids=lambda p: p.name)
def test_line_endings_are_unix(path: Path) -> None:
    """CRLF makes bash fail with `bad interpreter: /usr/bin/env bash^M`."""
    assert b"\r\n" not in path.read_bytes()


@pytest.mark.parametrize("path", SUBMIT, ids=lambda p: p.name)
def test_batch_jobs_set_up_their_environment(path: Path) -> None:
    text = read(path)
    assert "scripts/cluster/env.sh" in text, "must source the shared settings"
    assert "load_python" in text
    assert any(
        name in text for name in ("activate_venv", "activate_extras", "activate_vllm", "activate_annotator")
    )


#: The release pipeline runs in the locked environment; the optional steps get
#: their own, because umap-learn's numba dependency cannot coexist with the numpy
#: the lock pins. Getting this backwards would let an optional step rebuild the
#: corpus under an environment that does not match the reproducibility record.
LOCKED_JOBS = {"submit_corpus.sh", "submit_lexical.sh"}
EXTRAS_JOBS = {"submit_embed.sh", "submit_topics.sh", "submit_lemmas.sh", "submit_semantic.sh", "smoke.sh"}


def test_semantic_projection_reads_the_embedding_output_directory():
    import ast

    from lib.paths import EMBEDDINGS

    launcher = read(CLUSTER / "submit_semantic.sh")
    assert f'${{UNSC_EMBEDDINGS:-{EMBEDDINGS.relative_to(ROOT).as_posix()}}}' in launcher
    tree = ast.parse(read(ROOT / "scripts/21_semantic_map.py"))
    argument = next(node for node in ast.walk(tree) if isinstance(node, ast.Call)
                    and any(isinstance(arg, ast.Constant) and arg.value == "--embeddings" for arg in node.args))
    default = next(keyword.value for keyword in argument.keywords if keyword.arg == "default")
    assert isinstance(default, ast.Name) and default.id == "EMBEDDINGS"


@pytest.mark.parametrize("name", sorted(LOCKED_JOBS))
def test_the_release_pipeline_runs_in_the_locked_environment(name: str) -> None:
    text = code(CLUSTER / name)
    assert "activate_venv" in text
    assert "activate_extras" not in text


@pytest.mark.parametrize("name", sorted(EXTRAS_JOBS))
def test_the_optional_steps_run_in_the_extras_environment(name: str) -> None:
    text = code(CLUSTER / name)
    assert "activate_extras" in text


def test_setup_builds_three_isolated_environments() -> None:
    text = read(CLUSTER / "setup_env.sh")
    assert "--require-hashes" in text, "the locked environment must install with hashes"
    assert "$EXTRAS_VENV" in text
    assert "requirements-cluster.txt" in text
    assert "$VLLM_VENV" in text
    assert "requirements-vllm.txt" in text
    assert "--target \"$LLM_CLIENT_PACKAGES\"" in text
    assert "--target \"$VENV\"" not in text


def test_annotation_only_setup_cannot_modify_the_locked_environment() -> None:
    text = read(CLUSTER / "setup_annotation_env.sh")
    assert 'source "$(dirname "${BASH_SOURCE[0]}")/env.sh"' in text
    assert '--target "$LLM_CLIENT_PACKAGES"' in text
    assert 'source "$VLLM_VENV/bin/activate"' in text
    assert '--target "$VENV"' not in text
    assert 'source "$VENV/bin/activate"' not in text


@pytest.mark.parametrize("path", SUBMIT, ids=lambda p: p.name)
def test_batch_jobs_log_where_the_docs_say_to_look(path: Path) -> None:
    text = read(path)
    assert re.search(r"#SBATCH --output=logs/", text)
    assert re.search(r"#SBATCH --error=logs/", text)
    assert re.search(r"#SBATCH --time=", text)


@pytest.mark.parametrize("path", SUBMIT, ids=lambda p: p.name)
def test_batch_jobs_resolve_the_repo_from_slurm(path: Path) -> None:
    """A spooled copy of the script cannot find the repository from its own path."""
    assert "SLURM_SUBMIT_DIR" in read(path)


@pytest.mark.parametrize("path", [p for p in SCRIPTS if p.name not in LOCAL], ids=lambda p: p.name)
def test_cluster_side_scripts_do_not_hardcode_a_home(path: Path) -> None:
    text = read(path)
    assert "/workdir/$USER" in text or "$HOME" in text or "$REPO" in text or "$USER" not in text


def test_gpu_jobs_run_offline() -> None:
    """Compute nodes have no internet. A job that quietly downloaded its own
    weights would be a job whose model version depends on when it ran."""
    for name in ("submit_embed.sh", "smoke.sh", "serve_annotation.sh", "submit_annotate.sh"):
        assert "HF_HUB_OFFLINE" in read(CLUSTER / name)


def test_annotation_server_is_loopback_pinned_and_always_stopped() -> None:
    serve = read(CLUSTER / "serve_annotation.sh")
    unattended = read(CLUSTER / "submit_annotate.sh")
    for text in (serve, unattended):
        assert '--host 127.0.0.1' in text
        assert '--revision "$VLLM_MODEL_REVISION"' in text
        assert '--reasoning-parser "$VLLM_REASONING_PARSER"' in text
        assert "activate_vllm" in text
    assert "trap stop_server EXIT INT TERM" in unattended
    assert "activate_annotator" in unattended
    assert "OPENAI_API_KEY" not in unattended
    assert "scripts/probe_reasoning.py" in unattended
    assert '"$VLLM_REASONING_LEVELS"' in unattended


def test_each_annotation_profile_declares_a_reasoning_ladder() -> None:
    text = read(CLUSTER / "env.sh")
    for ladder in ("low,medium,xhigh", "low,high,xhigh", "low,high,max", "low,high"):
        assert ladder in text
    assert 'VLLM_REASONING_LOCATION:-enable_thinking' in text


def test_annotation_profiles_pin_every_selected_checkpoint() -> None:
    text = read(CLUSTER / "env.sh")
    expected = {
        "Qwen/Qwen3.8-27B": "1d4bf0f2ff6012fd82039f2fa52739d0dd7c60c0",
        "deepseek-ai/DeepSeek-V4-Flash-0731": "7872f01b1d1fe23eabc4c98b48bffcef5a386062",
        "google/gemma-4-31B-it": "842da3794eaa0b77d5f08bae87a17459d91ff475",
        "Qwen/Qwen4-35B-A3B-FP8": "4d35041fcd017a5608bd83bb65388757919d029c",
    }
    for model, revision in expected.items():
        assert model in text
        assert revision in text


def test_qwen4_is_served_from_its_own_pinned_environment() -> None:
    """No released vLLM loads qwen4_moe. Its server must not replace the one the
    published runs record, and the wheel it uses must be pinned by hash."""
    env = read(CLUSTER / "env.sh")
    assert "venv-vllm-qwen4" in env and "requirements-vllm-qwen4.txt" in env
    pins = read(ROOT / "requirements-vllm-qwen4.txt")
    assert "#sha256=" in pins and "937ab3837e9b19af5e79681c800e3c2edd3920e5" in pins
    assert "vllm==" in read(ROOT / "requirements-vllm.txt")
    for name in ("setup_env.sh", "setup_annotation_env.sh"):
        assert "${VLLM_REQUIREMENTS:-requirements-vllm.txt}" in read(CLUSTER / name)
    for name in ("serve_annotation.sh", "submit_annotate.sh"):
        text = read(CLUSTER / name)
        assert "--trust-remote-code" in text and "--language-model-only" in text


def test_annotation_smoke_output_cannot_be_a_committed_run() -> None:
    job = read(CLUSTER / "submit_annotate.sh")
    step = importlib.import_module("14_llm_annotate")
    from lib import model_runs
    from lib.paths import INTERIM, MODEL_ANNOTATIONS

    assert "UNSC_SMOKE" in job and "--smoke" in job
    assert model_runs.SMOKE_RUNS.is_relative_to(INTERIM)
    assert not model_runs.SMOKE_RUNS.is_relative_to(MODEL_ANNOTATIONS)
    assert step.SMOKE_RUNS == model_runs.SMOKE_RUNS


def annotation_arguments(**overrides: object) -> argparse.Namespace:
    """What 14's parser hands `run`, up to the checks made before any request."""
    values: dict[str, object] = {
        "run_id": "smoke-probe",
        "smoke": True,
        "limit": None,
        "concurrency": 4,
        "temperature": 0.0,
        "top_p": 1.0,
    }
    return argparse.Namespace(**{**values, **overrides})


def test_a_smoke_annotation_without_a_limit_is_refused(tmp_path, monkeypatch, capsys) -> None:
    """A smoke run must never cover the full corpus: 14 stops before it asks
    anything, and with a limit the same run gets past that check."""
    step = importlib.import_module("14_llm_annotate")
    monkeypatch.setattr(step, "SMOKE_RUNS", tmp_path / "smoke")
    monkeypatch.setattr(step, "ensure_dirs", lambda: None)
    monkeypatch.delenv("VLLM_BASE_URL", raising=False)

    with pytest.raises(SystemExit):
        step.run(annotation_arguments())
    assert "--smoke requires --limit" in capsys.readouterr().err

    with pytest.raises(SystemExit):
        step.run(annotation_arguments(limit=5))
    refused = capsys.readouterr().err
    assert "--smoke requires --limit" not in refused
    assert "VLLM_BASE_URL is not set" in refused


def test_the_topic_job_does_not_request_a_gpu() -> None:
    """NMF, UMAP and HDBSCAN are CPU work; a reserved idle card is queue time
    taken from someone who needs one."""
    assert "--gres=gpu" not in read(CLUSTER / "submit_topics.sh")


def test_lemma_workers_do_not_multiply_blas_threads() -> None:
    text = code(CLUSTER / "submit_lemmas.sh")
    for name in ("OMP", "MKL", "OPENBLAS", "BLIS", "NUMEXPR"):
        assert f"{name}_NUM_THREADS=1" in text.split("set_threads", 1)[1]


def test_the_topic_job_refuses_to_run_without_embeddings() -> None:
    text = read(CLUSTER / "submit_topics.sh")
    assert "vectors.npy" in text and "exit 1" in text


def test_the_smoke_test_cannot_overwrite_a_real_run(monkeypatch, capsys) -> None:
    """`atomic_directory` replaces its target wholesale, so a 256-speech test
    would leave something indistinguishable from a corpus artefact.

    06 is run up to the point where it would load the model, which needs a GPU
    stack CI does not have, and the directory it announces is read off its log.
    """
    assert "--limit" in read(CLUSTER / "smoke.sh")
    step = importlib.import_module("06_embed")
    from lib.paths import DERIVED, EMBEDDINGS, rel

    assert step.SMOKE.parent == DERIVED and step.SMOKE != EMBEDDINGS

    class ModelWouldLoad(Exception):
        pass

    def load_model(*args: object, **kwargs: object) -> None:
        raise ModelWouldLoad

    corpus = make_speeches([{"has_genocide": False} for _ in range(5)])
    monkeypatch.setattr(step, "ensure_dirs", lambda: None)
    monkeypatch.setattr(step.frames, "read", lambda path, columns=None: corpus[columns])
    monkeypatch.setattr(step.embeddings, "load_model", load_model)

    with pytest.raises(ModelWouldLoad):
        step.run(None, 3, None, "float16", 10)
    assert f"writing to {rel(step.SMOKE)}" in capsys.readouterr().out

    with pytest.raises(ModelWouldLoad):
        step.run(None, 0, None, "float16", 10)
    assert "writing to" not in capsys.readouterr().out


# --- Documentation and configuration agree ---------------------------------


def test_every_script_named_in_the_docs_exists() -> None:
    docs = (ROOT / "docs" / "CLUSTER.md").read_text(encoding="utf-8")
    named = set(re.findall(r"scripts/cluster/([\w.-]+\.sh)", docs))
    assert named, "CLUSTER.md should show how to run something"
    missing = sorted(name for name in named if not (CLUSTER / name).exists())
    assert not missing, f"CLUSTER.md refers to scripts that do not exist: {missing}"


def test_every_model_key_named_in_the_docs_is_in_the_registry() -> None:
    registry = yaml.safe_load(
        (ROOT / "config" / "embedding_models.yml").read_text(encoding="utf-8")
    )
    docs = (ROOT / "docs" / "CLUSTER.md").read_text(encoding="utf-8")
    for key in re.findall(r"UNSC_MODEL=([\w.-]+)", docs):
        assert key in registry["models"], f"CLUSTER.md offers unknown model `{key}`"


def test_slurm_logs_are_not_committed() -> None:
    ignored = (ROOT / ".gitignore").read_text(encoding="utf-8")
    assert "logs/" in ignored


def test_the_gpu_requirements_are_separate_from_the_pinned_pipeline() -> None:
    """Steps 00-09 must stay installable from the hashed lock alone."""
    gpu = (ROOT / "requirements-cluster.txt").read_text(encoding="utf-8")
    assert "torch" in gpu
    assert "spacy" in gpu
    lock = (ROOT / "requirements.lock").read_text(encoding="utf-8")
    assert "torch" not in lock.lower()


# --- Step order ------------------------------------------------------------


def test_embeddings_are_step_06_and_topics_step_07(tmp_path, monkeypatch, capsys) -> None:
    """07 reads 06's vectors; the reverse numbering would make an earlier step
    depend on a later one. 06 writes the directory 07 reads, and 07 refuses to
    start without it and says which step to run."""
    from lib.paths import EMBEDDINGS, TOPICS

    embed = importlib.import_module("06_embed")
    topic = importlib.import_module("07_topics")
    assert embed.EMBEDDINGS == topic.EMBEDDINGS == EMBEDDINGS
    assert TOPICS != EMBEDDINGS

    monkeypatch.setattr(topic, "EMBEDDINGS", tmp_path / "embeddings")
    with pytest.raises(SystemExit):
        topic.load_vectors(pd.Series(["r0"]))
    assert "run 06_embed.py first" in capsys.readouterr().err


#: Everything 07 writes into data/derived/topics/. The dashboard must be unable
#: to reach any of it, and the projection files are the ones most likely to be
#: reached for: a scatter plot of speeches is the single most shippable-looking
#: thing in this repository, and docs/PLAN.md §4 says it is not evidence.
TOPIC_FILES = [
    "nmf.json",
    "embedding.json",
    "evaluation.json",
    "projection.json",
    "projection_year.png",
    "projection_speaker.png",
    "projection_cluster.png",
    "assignments.parquet",
    "intrusion_task.csv",
    "intrusion_key.csv",
]


def test_topics_stay_out_of_the_dashboard() -> None:
    """docs/PLAN.md §4 defers topic modelling; 07 produces evaluation evidence,
    not a release artefact, and nothing in web/ may read it."""
    export = (ROOT / "scripts" / "export_web.py").read_text(encoding="utf-8")
    assert "TOPICS" not in export, "export_web.py must not read data/derived/topics"
    assert "EMBEDDINGS" not in export, "the dashboard ships no vectors"
    assert "derived/topics" not in export
    for name in TOPIC_FILES:
        assert name not in export, f"export_web.py must not read {name}"


def test_the_step_writes_every_file_the_guarantee_covers() -> None:
    """The list above is only a guarantee if it is the list of what 07 writes.
    A new artefact that nothing checks is a new artefact nothing protects.

    Read from 07's source, deliberately: running 07 needs scikit-learn, UMAP
    and HDBSCAN, which CI does not install, and the file names are written
    inline where the step stages its directory rather than kept in a constant
    a test could import."""
    step = (ROOT / "scripts" / "07_topics.py").read_text(encoding="utf-8")
    for name in TOPIC_FILES:
        assert name in step, f"07 no longer writes {name} — update TOPIC_FILES"


def test_the_dashboard_never_learns_the_projection_exists() -> None:
    """Asserted over the source the dashboard is built from, not only over the
    exporter: a hand-copied PNG would bypass export_web.py entirely."""
    sources = [
        path
        for path in (ROOT / "web" / "src").rglob("*")
        if path.suffix in {".ts", ".js", ".svelte", ".json", ".html"} and path.is_file()
    ]
    assert sources, "web/src should contain the dashboard"
    for path in sources:
        text = path.read_text(encoding="utf-8", errors="ignore")
        for name in ("projection.json", "projection_year.png", "derived/topics"):
            assert name not in text, f"{path.name} reaches {name}"


def test_push_code_excludes_local_web_payload_and_caches() -> None:
    text = read(CLUSTER / "push_code.sh")
    for pattern in ("web/static/data", ".mypy_cache", ".claude", "web/coverage", "dist"):
        assert pattern in text, f"push_code.sh should exclude {pattern}"


def test_the_projection_never_becomes_a_column_of_the_assignments_table() -> None:
    """Coordinates joined to a row_id are a map waiting to be drawn by someone
    who never read the note. The parquet carries labels and nothing else."""
    step = (ROOT / "scripts" / "07_topics.py").read_text(encoding="utf-8")
    table = step.split("assignments = pd.DataFrame(", 1)[1].split("\n    )", 1)[0]
    assert "row_id" in table, "the split found the wrong block"
    for name in ("coordinates", "projection", "umap"):
        assert name not in table.lower(), f"the assignments table carries `{name}`"
