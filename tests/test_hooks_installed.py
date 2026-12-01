"""Outside CI, warn when this copy of the repository has the privacy hooks off.

The hooks are the only check that runs before anything is published; CI runs
afterwards. A fresh clone has them off until `git config core.hooksPath .githooks`.
"""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
HOOKS = ("pre-commit", "commit-msg", "pre-push")


def test_hooks_are_executable() -> None:
    for name in HOOKS:
        assert os.access(ROOT / ".githooks" / name, os.X_OK), name


@pytest.mark.skipif(bool(os.environ.get("CI")), reason="CI runs no commits or pushes")
def test_hooks_are_installed_in_this_copy() -> None:
    result = subprocess.run(
        ["git", "-C", str(ROOT), "config", "--get", "core.hooksPath"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.stdout.strip() == ".githooks", (
        "privacy hooks are off in this copy: run git config core.hooksPath .githooks"
    )
