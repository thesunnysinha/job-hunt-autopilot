"""The personal-data scan reads what can be committed, and nothing else."""
import os
import shutil
import subprocess
import sys
import uuid
from contextlib import contextmanager
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
MADE_UP_NUMBER = "9" + "0" * 9  # built at run time so this file passes the scan itself


@contextmanager
def probe(suffix):
    path = REPO / "tests" / f"scan_probe_{uuid.uuid4().hex}{suffix}"
    path.write_text(MADE_UP_NUMBER)
    try:
        yield path
    finally:
        path.unlink()


def validate(repo=REPO, **env):
    clean = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
    return subprocess.run([sys.executable, str(repo / "scripts" / "validate.py")], capture_output=True, text=True,
                          env={**clean, **env})


def copy_repo(dest):
    """The parts validate.py reads, plus one failing eval case so there is an earlier error to keep."""
    for name in ("plugin", "scripts", "evals"):
        shutil.copytree(REPO / name, dest / name, ignore=shutil.ignore_patterns("__pycache__", "node_modules", "results"))
    shutil.copy(REPO / "README.md", dest / "README.md")
    (dest / "evals" / "empty-case").mkdir()
    return dest


def test_scan_ignores_git_ignored_files():
    with probe(".pyc") as path:  # *.pyc is in .gitignore
        run = validate()
    assert path.name not in run.stdout + run.stderr


def test_scan_reads_new_files_not_yet_added_to_git():
    with probe(".txt") as path:
        run = validate()
    assert run.returncode == 1, run.stdout + run.stderr
    assert f"tests/{path.name}: looks like it contains a phone number" in run.stdout


def test_a_listing_without_the_validator_itself_is_an_error(tmp_path):
    # A copy inside a folder that a parent repo ignores: git succeeds and lists nothing.
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    (tmp_path / ".gitignore").write_text("copy/\n")
    run = validate(copy_repo(tmp_path / "copy"))
    assert run.returncode == 1, run.stdout + run.stderr
    assert "personal-data scan did not run" in run.stdout
    assert "evals/empty-case" in run.stdout


@pytest.mark.parametrize("env", [{"GIT_DIR": "no-such-dir"}, {"PATH": ""}], ids=["git fails", "git missing"])
def test_git_that_cannot_list_is_a_clear_error(tmp_path, env):
    run = validate(copy_repo(tmp_path), **env)
    assert run.returncode == 1, run.stdout + run.stderr
    assert "cannot list files with git, personal-data scan did not run" in run.stdout
    assert "evals/empty-case" in run.stdout
    assert "Traceback" not in run.stderr
