"""Two sweeps on the same cases, compared case by case.

Per-model intervals at these sizes overlap whatever the models are, so the
comparison that can tell two reviewers apart is paired: the cases one caught
and the other missed. An unfinished run counts as a miss here, so a model that
gives up does not look better for it. The same code compares two runs of one
model, which measures run-to-run noise.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from crew_v2.evals.run import read_json


def caught_strictly(judgement: dict[str, Any]) -> bool | None:
    """True or False for a seeded case; an unfinished run is a miss; None if unjudged."""
    if judgement.get("kind") != "seeded":
        return None
    if not judgement.get("finished"):
        return False
    caught = judgement.get("caught")
    return None if caught is None else bool(caught)


def exact_mcnemar(only_a: int, only_b: int) -> float:
    """Two-sided exact p-value: are the discordant cases split evenly?"""
    n = only_a + only_b
    if n == 0:
        return 1.0
    k = min(only_a, only_b)
    tail = sum(math.comb(n, i) for i in range(k + 1)) / 2**n
    return min(1.0, 2 * tail)


def paired_difference(
    pairs: list[tuple[bool, bool]], resamples: int = 2000, seed: int = 0
) -> tuple[float, float]:
    """A percentile bootstrap 95% interval for rate(a) - rate(b), resampling cases."""
    if not pairs:
        return 0.0, 0.0
    rng = random.Random(seed)
    n = len(pairs)
    diffs = sorted(
        sum(int(a) - int(b) for a, b in rng.choices(pairs, k=n)) / n for _ in range(resamples)
    )
    return diffs[int(0.025 * resamples)], diffs[min(resamples - 1, int(0.975 * resamples))]


@dataclass
class Comparison:
    a: str
    b: str
    cases: int  # seeded cases judged in both
    both: int
    only_a: list[str]
    only_b: list[str]
    neither: int
    p_value: float
    difference: float  # catch rate of a minus b, unfinished counted as misses
    interval: tuple[float, float]
    clean_failed_only_a: list[str]
    clean_failed_only_b: list[str]
    missing: list[str]  # cases judged in one sweep only


def _judgements(out: Path) -> dict[str, dict[str, Any]]:
    return {p.stem: read_json(p) for p in sorted((out / "judgements").glob("*.json"))}


def compare(a: Path, b: Path) -> Comparison:
    """a and b are one model's directories: <out>/<model>."""
    ja, jb = _judgements(a), _judgements(b)
    pairs: list[tuple[bool, bool]] = []
    only_a: list[str] = []
    only_b: list[str] = []
    clean_a: list[str] = []
    clean_b: list[str] = []
    missing = sorted(set(ja) ^ set(jb))
    for case in sorted(set(ja) & set(jb)):
        x, y = ja[case], jb[case]
        if x.get("kind") == "clean":
            fa = bool(x.get("finished")) and x.get("outcome") == "fail"
            fb = bool(y.get("finished")) and y.get("outcome") == "fail"
            if fa and not fb:
                clean_a.append(case)
            if fb and not fa:
                clean_b.append(case)
            continue
        ca, cb = caught_strictly(x), caught_strictly(y)
        if ca is None or cb is None:
            missing.append(case)
            continue
        pairs.append((ca, cb))
        if ca and not cb:
            only_a.append(case)
        if cb and not ca:
            only_b.append(case)
    n = len(pairs)
    return Comparison(
        a=str(a),
        b=str(b),
        cases=n,
        both=sum(1 for x, y in pairs if x and y),
        only_a=only_a,
        only_b=only_b,
        neither=sum(1 for x, y in pairs if not x and not y),
        p_value=exact_mcnemar(len(only_a), len(only_b)),
        difference=(len(only_a) - len(only_b)) / n if n else 0.0,
        interval=paired_difference(pairs),
        clean_failed_only_a=clean_a,
        clean_failed_only_b=clean_b,
        missing=sorted(missing),
    )


def render_comparison(c: Comparison) -> str:
    lo, hi = c.interval
    lines = [
        f"# Paired comparison: {Path(c.a).name} (a) and {Path(c.b).name} (b)",
        "",
        f"Seeded cases judged in both: {c.cases}. Unfinished runs count as misses.",
        "",
        "| | |",
        "|---|---|",
        f"| Caught by both | {c.both} |",
        f"| Caught by a only | {len(c.only_a)}: {', '.join(c.only_a) or '-'} |",
        f"| Caught by b only | {len(c.only_b)}: {', '.join(c.only_b) or '-'} |",
        f"| Caught by neither | {c.neither} |",
        f"| Catch rate a minus b | {c.difference:+.0%} (95% CI {lo:+.0%} to {hi:+.0%}) |",
        f"| Exact McNemar test, two-sided | p = {c.p_value:.3f} |",
        f"| Clean changes failed by a only | {', '.join(c.clean_failed_only_a) or '-'} |",
        f"| Clean changes failed by b only | {', '.join(c.clean_failed_only_b) or '-'} |",
    ]
    if c.missing:
        lines += ["", "Not compared (judged in one sweep only, or unjudged): " + ", ".join(c.missing)]
    return "\n".join(lines) + "\n"
