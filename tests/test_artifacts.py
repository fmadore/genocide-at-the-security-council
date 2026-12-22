"""Atomic artefact writes and machine-readable provenance."""

from __future__ import annotations

import json
import os
import subprocess

import pytest
from lib import artifacts

SHA = "0123456789abcdef0123456789abcdef01234567"


def test_atomic_text_replaces_the_complete_file(tmp_path):
    target = tmp_path / "result.json"
    target.write_text("old", encoding="utf-8")
    artifacts.atomic_write_text(target, "new")
    assert target.read_text(encoding="utf-8") == "new"
    assert not list(tmp_path.glob("*.tmp"))


def test_json_artifact_carries_its_analysis_hash(tmp_path):
    target = tmp_path / "result.json"
    payload = {
        "meta": {"script": "04_series.py", "generated": "2026-01-01", "git_commit": SHA},
        "periods": [1992],
    }
    artifacts.atomic_write_json(target, payload)
    written = json.loads(target.read_text(encoding="utf-8"))
    assert written["meta"]["analysis_hash"] == artifacts.analysis_hash(payload)


def test_analysis_hash_ignores_time_commit_and_its_previous_value():
    first = {
        "meta": {
            "script": "04_series.py",
            "generated": "2026-01-01",
            "git_commit": SHA,
            "analysis_hash": "stale",
        },
        "periods": [1992],
    }
    second = {
        **first,
        "meta": {
            **first["meta"],
            "generated": "2026-08-24",
            "git_commit": f"{SHA}-dirty",
            "analysis_hash": "different-stale-value",
        },
    }
    assert artifacts.analysis_hash(first) == artifacts.analysis_hash(second)


def test_analysis_hash_changes_with_data_or_declared_configuration():
    original = {
        "meta": {"script": "04_series.py", "configs": [{"path": "lexicon.yml", "sha256": "a"}]},
        "periods": [1992],
    }
    changed_data = {**original, "periods": [1992, 1993]}
    changed_config = {
        **original,
        "meta": {
            **original["meta"],
            "configs": [{"path": "lexicon.yml", "sha256": "b"}],
        },
    }
    assert artifacts.analysis_hash(original) != artifacts.analysis_hash(changed_data)
    assert artifacts.analysis_hash(original) != artifacts.analysis_hash(changed_config)


def test_analysis_hash_is_independent_of_mapping_order():
    first = {"meta": {"script": "04_series.py", "version": 2}, "periods": [1992]}
    reordered = {"periods": [1992], "meta": {"version": 2, "script": "04_series.py"}}
    assert artifacts.analysis_hash(first) == artifacts.analysis_hash(reordered)


def test_atomic_path_leaves_the_previous_file_and_no_debris_on_failure(tmp_path):
    # The property `frames.write` now borrows rather than re-implementing: a
    # writer that dies part-way must leave the last complete artefact in place,
    # because the next stage cannot tell a truncated parquet from a short one.
    target = tmp_path / "speeches.parquet"
    target.write_bytes(b"complete")

    with pytest.raises(RuntimeError, match="stop"), artifacts.atomic_path(target) as temp:
        temp.write_bytes(b"half a file")
        raise RuntimeError("stop")

    assert target.read_bytes() == b"complete"
    assert not list(tmp_path.glob("*.tmp"))


def test_atomic_directory_keeps_the_previous_version_on_failure(tmp_path):
    target = tmp_path / "payload"
    target.mkdir()
    (target / "old.txt").write_text("old", encoding="utf-8")

    with (
        pytest.raises(RuntimeError, match="stop"),
        artifacts.atomic_directory(target) as staged,
    ):
        (staged / "new.txt").write_text("new", encoding="utf-8")
        raise RuntimeError("stop")

    assert (target / "old.txt").read_text(encoding="utf-8") == "old"
    assert not (target / "new.txt").exists()


# --- Recording the commit outside a repository -----------------------------
#
# The cluster receives the working tree without `.git`, so `git rev-parse` there
# answers nothing and every manifest a GPU step wrote said "unknown".


def _git(root, *args):
    return subprocess.run(
        ["git", *args],
        cwd=root,
        check=True,
        text=True,
        capture_output=True,
    ).stdout.strip()


@pytest.fixture
def git_repo(tmp_path):
    _git(tmp_path, "init", "--quiet")
    _git(tmp_path, "config", "user.name", "Test Author")
    _git(tmp_path, "config", "user.email", "test@example.invalid")
    (tmp_path / "tracked.txt").write_text("committed\n", encoding="utf-8")
    _git(tmp_path, "add", "tracked.txt")
    _git(tmp_path, "commit", "--quiet", "-m", "Initial commit")
    return tmp_path


def test_a_clean_repository_records_its_commit(git_repo):
    assert artifacts.git_commit(git_repo) == _git(git_repo, "rev-parse", "HEAD")


def test_a_tracked_file_rewritten_with_the_same_bytes_is_not_a_change(git_repo):
    """Restoring a cache over a tracked file changes its timestamp, not its content."""
    tracked = git_repo / _git(git_repo, "ls-files").splitlines()[0]
    content = tracked.read_bytes()
    tracked.unlink()
    tracked.write_bytes(content)
    os.utime(tracked, (1, 1))
    assert artifacts.git_commit(git_repo) == _git(git_repo, "rev-parse", "HEAD")


def test_a_modified_tracked_file_marks_the_commit_dirty(git_repo):
    (git_repo / "tracked.txt").write_text("modified\n", encoding="utf-8")
    assert artifacts.git_commit(git_repo) == f"{_git(git_repo, 'rev-parse', 'HEAD')}-dirty"


def test_a_staged_change_marks_the_commit_dirty(git_repo):
    (git_repo / "tracked.txt").write_text("staged\n", encoding="utf-8")
    _git(git_repo, "add", "tracked.txt")
    assert artifacts.git_commit(git_repo) == f"{_git(git_repo, 'rev-parse', 'HEAD')}-dirty"


def test_an_untracked_file_marks_the_commit_dirty(git_repo):
    (git_repo / "untracked.txt").write_text("new\n", encoding="utf-8")
    assert artifacts.git_commit(git_repo) == f"{_git(git_repo, 'rev-parse', 'HEAD')}-dirty"


def test_an_ignored_file_does_not_mark_the_commit_dirty(git_repo):
    (git_repo / ".gitignore").write_text("ignored.txt\n", encoding="utf-8")
    _git(git_repo, "add", ".gitignore")
    _git(git_repo, "commit", "--quiet", "-m", "Ignore generated file")
    (git_repo / "ignored.txt").write_text("generated\n", encoding="utf-8")
    assert artifacts.git_commit(git_repo) == _git(git_repo, "rev-parse", "HEAD")


def test_the_stamp_names_the_commit_when_there_is_no_repository(tmp_path):
    (tmp_path / artifacts.COMMIT_STAMP).write_text(f"{SHA}\n", encoding="utf-8")
    assert artifacts.git_commit(tmp_path) == SHA


def test_an_uncommitted_tree_is_recorded_as_dirty(tmp_path):
    """The sha then locates the neighbourhood of the code, not the code."""
    (tmp_path / artifacts.COMMIT_STAMP).write_text(f"{SHA}-dirty\n", encoding="utf-8")
    assert artifacts.git_commit(tmp_path) == f"{SHA}-dirty"


@pytest.mark.parametrize(
    "content", ["", "unknown", "not-a-sha", "0123abc", f"{SHA} extra", f"{SHA}-DIRTY"]
)
def test_a_stamp_that_is_not_a_commit_is_refused(tmp_path, content):
    """A manifest naming a wrong commit is worse than one naming none."""
    (tmp_path / artifacts.COMMIT_STAMP).write_text(content, encoding="utf-8")
    assert artifacts.git_commit(tmp_path) == "unknown"


def test_no_repository_and_no_stamp_is_unknown(tmp_path):
    assert artifacts.git_commit(tmp_path) == "unknown"


def test_provenance_carries_the_stamped_commit(tmp_path):
    (tmp_path / artifacts.COMMIT_STAMP).write_text(SHA, encoding="utf-8")
    assert artifacts.provenance(tmp_path, "07_topics.py")["git_commit"] == SHA


def test_tree_digest_changes_with_content(tmp_path):
    target = tmp_path / "payload"
    target.mkdir()
    item = target / "one.txt"
    item.write_text("one", encoding="utf-8")
    first = artifacts.describe_tree(target)
    item.write_text("two", encoding="utf-8")
    second = artifacts.describe_tree(target)
    assert first["sha256"] != second["sha256"]
    assert second["files"] == 1


def test_provenance_refuses_a_declared_input_that_is_missing(tmp_path):
    present = tmp_path / "present.txt"
    present.write_text("x", encoding="utf-8")
    with pytest.raises(FileNotFoundError, match=r"absent\.txt"):
        artifacts.provenance(
            tmp_path, "20_actor_year.py", inputs=[present, tmp_path / "absent.txt"]
        )


def test_provenance_records_an_optional_input_as_absent_rather_than_dropping_it(tmp_path):
    present = tmp_path / "present.txt"
    present.write_text("x", encoding="utf-8")
    meta = artifacts.provenance(
        tmp_path, "20_actor_year.py", inputs=[present], optional=[tmp_path / "second.txt"]
    )
    assert [item["path"] for item in meta["inputs"]] == ["present.txt"]
    assert meta["absent_optional"] == ["second.txt"]


# --- The code that ran -----------------------------------------------------
#
# Five steps used to list their own `lib` files in `configs`, and every list was
# shorter than the step's imports. The closure is now read from the source.


def test_provenance_records_the_script_and_every_module_it_can_execute(tmp_path):
    code = {item["path"]: item for item in artifacts.provenance(tmp_path, "20_actor_year.py")["code"]}
    # The three the hand list left out, and the module `council` reaches
    # through a relative import of its own.
    for name in ("actors", "council", "frames", "series", "paths", "artifacts"):
        assert f"scripts/lib/{name}.py" in code
    assert "scripts/lib/__init__.py" in code
    script = artifacts.SCRIPTS / "20_actor_year.py"
    assert code["scripts/20_actor_year.py"]["sha256"] == artifacts.sha256(script)


def test_a_maintenance_tool_is_found_under_tools(tmp_path):
    code = artifacts.provenance(tmp_path, "prepare_research_review.py")["code"]
    assert code[0]["path"] == "tools/prepare_research_review.py"


def test_provenance_refuses_a_script_that_does_not_exist(tmp_path):
    with pytest.raises(FileNotFoundError, match=r"no_such_step\.py"):
        artifacts.provenance(tmp_path, "no_such_step.py")


def test_the_closure_follows_relative_imports_wherever_they_are(tmp_path):
    script = tmp_path / "probe.py"
    script.write_text(
        "from lib import council\n\n\ndef late():\n    from lib.kwic import build\n",
        encoding="utf-8",
    )
    names = {path.stem for path in artifacts.lib_closure(script)}
    # `council` imports `paths`, which imports `artifacts`; the import inside a
    # function body counts, because the step can execute it.
    assert {"council", "paths", "artifacts", "kwic"} <= names
    assert "usage" not in names


def test_analysis_hash_ignores_the_code_that_computed_the_same_payload():
    first = {"meta": {"script": "04_series.py", "code": [{"path": "s.py", "sha256": "a"}]}, "x": [1]}
    edited = {**first, "meta": {**first["meta"], "code": [{"path": "s.py", "sha256": "b"}]}}
    assert artifacts.analysis_hash(first) == artifacts.analysis_hash(edited)


# --- A provenance block shared by many files -------------------------------

SHARED = {
    "script": "09_export_speeches.py",
    "generated": "2026-10-09T00:00:00Z",
    "git_commit": SHA,
    "lexicon_version": 8,
    "inputs": [{"path": "speeches_flagged.parquet", "sha256": "a"}],
    "configs": [{"path": "lexicon.yml", "sha256": "b"}],
    "code": [{"path": "s.py", "sha256": "c"}],
}


def test_a_file_sharing_its_provenance_keeps_what_cites_it_and_the_whole_hash(tmp_path):
    """The cut file's hash is the uncut file's, so it identifies the same analysis."""
    whole = {"meta": SHARED, "basename": "SC07000-01", "speeches": [{"id": "SC07000-01-001"}]}
    cut = artifacts.shared_provenance(whole, ("script", "lexicon_version"), "meetings.json")

    assert cut["meta"] == {
        "script": "09_export_speeches.py",
        "lexicon_version": 8,
        "provenance": "meetings.json",
        "analysis_hash": artifacts.analysis_hash(whole),
    }
    target = tmp_path / "SC07000-01.json.gz"
    artifacts.atomic_write_json_gzip(target, cut, hashed=True)
    written = artifacts.read_json(target)
    assert written == cut
    # Checked as the docstring says: the shared block put back, then hashed.
    assert isinstance(written, dict)
    restored = {**written, "meta": SHARED}
    assert artifacts.analysis_hash(restored) == written["meta"]["analysis_hash"]


def test_a_shared_hash_still_moves_with_the_shared_inputs():
    """The block is out of the file, not out of the identity."""
    body = {"basename": "SC07000-01"}
    moved = {**SHARED, "inputs": [{"path": "speeches_flagged.parquet", "sha256": "z"}]}
    first = artifacts.shared_provenance({"meta": SHARED, **body}, ("script",), "meetings.json")
    second = artifacts.shared_provenance({"meta": moved, **body}, ("script",), "meetings.json")
    assert first["meta"]["analysis_hash"] != second["meta"]["analysis_hash"]


# --- One CSV writer --------------------------------------------------------


def test_csv_artefacts_end_lines_with_a_newline_on_every_platform(tmp_path):
    import pandas as pd

    frame = pd.DataFrame({"word": ["a", "b"], "count": [1, 2]})
    target = tmp_path / "table.csv"
    artifacts.atomic_write_csv(target, frame)
    assert target.read_bytes() == b"word,count\na,1\nb,2\n"
    rows = [{"word": "a", "count": 1}, {"word": "b", "count": 2}]
    artifacts.atomic_write_csv(target, rows)
    assert target.read_bytes() == b"word,count\na,1\nb,2\n"
    assert not list(tmp_path.glob("*.tmp"))


def test_a_row_writer_takes_its_columns_from_the_first_row_or_from_the_caller():
    rows = [{"b": 1, "a": "x,y"}]
    assert artifacts.csv_text(rows) == 'b,a\n1,"x,y"\n'
    assert artifacts.csv_text(rows, fieldnames=["a", "b"]) == 'a,b\n"x,y",1\n'
    assert artifacts.csv_text([], fieldnames=["a"]) == "a\n"


def test_a_gzipped_artefact_is_byte_identical_and_readable(tmp_path):
    first, second = tmp_path / "a.json.gz", tmp_path / "b.json.gz"
    artifacts.atomic_write_json_gzip(first, {"meta": {}, "speeches": [1, 2]})
    artifacts.atomic_write_json_gzip(second, {"meta": {}, "speeches": [1, 2]})
    assert first.read_bytes() == second.read_bytes()
    assert artifacts.read_json(first)["speeches"] == [1, 2]
