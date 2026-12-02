"""The real-regression set (0017): its files are complete and match the frozen lists.

The witnesses themselves are checked by evals/real/author.py, which needs the
network and each project's dependencies; this test does not.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from crew_v2.evals.cases import load_set

REAL = Path(__file__).resolve().parents[1] / "evals" / "real"
SET = load_set(REAL)
LICENCES = {"MIT", "Apache-2.0", "Apache-2.0 OR BSD-2-Clause", "BSD-3-Clause", "BSD-2-Clause"}


def frozen(name: str) -> list[dict[str, Any]]:
    return json.loads((REAL / name).read_text())["rows"]


def test_every_case_is_a_real_change_under_a_permissive_licence() -> None:
    for case in SET.cases:
        assert case.source is not None, case.id
        assert case.source.licence in LICENCES, case.id
        assert case.category.startswith("real: "), case.id


def test_seeded_cases_come_from_accepted_pairs_with_a_witness() -> None:
    accepted = {(r["change"], r["fix"]) for r in frozen("candidates.json") if r["accepted"]}
    for case in SET.cases:
        if not case.seeded:
            continue
        assert case.source is not None and case.bug is not None
        pair = (int(case.source.change.rsplit("/", 1)[1]), int(case.source.fix.rsplit("/", 1)[1]))
        assert pair in accepted, case.id
        witness = json.loads((REAL / "cases" / case.id / "witness.json").read_text())
        assert witness["witness"], case.id
        assert "TODO" not in case.bug.description, case.id


def test_cases_with_no_known_defect_come_from_the_frozen_list() -> None:
    accepted = {r["change"] for r in frozen("clean_candidates.json") if r["accepted"]}
    for case in SET.cases:
        if case.seeded:
            continue
        assert case.source is not None and not case.source.fix and case.bug is None
        assert int(case.source.change.rsplit("/", 1)[1]) in accepted, case.id


def test_the_cutoff_line_holds() -> None:
    for row in frozen("candidates.json"):
        if row["accepted"]:
            assert "2026-08-01" <= row["change_merged"] <= row["fix_merged"], row
