"""The version must be identical everywhere a release writes it."""

import tomllib
from pathlib import Path

import okflint

_REPO_ROOT = Path(__file__).resolve().parent.parent


def test_version_pyproject_lock_and_package_are_identical() -> None:
    pyproject = tomllib.loads(
        (_REPO_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    )
    lock = tomllib.loads((_REPO_ROOT / "uv.lock").read_text(encoding="utf-8"))
    locked = [p["version"] for p in lock["package"] if p["name"] == "okflint"]

    assert locked == [pyproject["project"]["version"]]
    assert okflint.__version__ == pyproject["project"]["version"]
