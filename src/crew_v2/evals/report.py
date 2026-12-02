"""The numbers, computed from a sweep's files alone (0010).

Per model: the catch rate (any severity, and must-fix only) with a Wilson 95%
interval over finished seeded cases; how often a clean change was failed; false
alarms per clean review and cost per review as means with a bootstrap interval.
Small sets give wide intervals; the report always prints them with n.
"""

from __future__ import annotations

import math
import random
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from crew_v2.evals.run import read_json

Z95 = 1.959964


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """The Wilson score interval for k successes in n trials."""
    if n == 0:
        return 0.0, 1.0
    p = k / n
    denominator = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denominator
    spread = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denominator
    return max(0.0, centre - spread), min(1.0, centre + spread)


def bootstrap_mean(
    values: Sequence[float], resamples: int = 2000, seed: int = 0
) -> tuple[float, float]:
    """A percentile bootstrap 95% interval for the mean, seeded so reports repeat."""
    if not values:
        return 0.0, 0.0
    rng = random.Random(seed)
    n = len(values)
    means = sorted(sum(rng.choices(values, k=n)) / n for _ in range(resamples))
    return means[int(0.025 * resamples)], means[min(resamples - 1, int(0.975 * resamples))]


@dataclass(frozen=True)
class Rate:
    k: int
    n: int

    @property
    def interval(self) -> tuple[float, float]:
        return wilson(self.k, self.n)

    def __str__(self) -> str:
        if self.n == 0:
            return "no data (n = 0)"
        lo, hi = self.interval
        return f"{self.k}/{self.n} = {self.k / self.n:.0%} (95% CI {lo:.0%} to {hi:.0%})"


@dataclass(frozen=True)
class Mean:
    values: tuple[float, ...]
    unit: str = ""

    @property
    def value(self) -> float:
        return sum(self.values) / len(self.values) if self.values else 0.0

    def __str__(self) -> str:
        if not self.values:
            return "no data (n = 0)"
        lo, hi = bootstrap_mean(self.values)
        u = self.unit
        if u == "$":
            return f"${self.value:.4f} (95% CI ${lo:.4f} to ${hi:.4f}, n = {len(self.values)})"
        return f"{self.value:.2f} (95% CI {lo:.2f} to {hi:.2f}, n = {len(self.values)})"


@dataclass
class Report:
    model: str
    cases: int
    catch: Rate
    catch_must_fix: Rate
    catch_strict: Rate  # unfinished seeded runs counted as misses
    clean_failed: Rate
    false_alarms: Mean
    extra_alarms: Mean
    cost: Mean
    review_usd: float
    judge_usd: float
    unfinished: dict[str, int]
    unjudged: list[str]
    not_judged: list[str]
    hand_check: list[dict[str, Any]]
    versions: dict[str, list[str]] = field(default_factory=lambda: dict[str, list[str]]())


def build_report(out: Path) -> Report:
    """out is one model's directory: <out>/<model>."""
    records = {p.stem: read_json(p) for p in sorted((out / "records").glob("*.json"))}
    judgements = {p.stem: read_json(p) for p in sorted((out / "judgements").glob("*.json"))}
    seeded = [j for j in judgements.values() if j["kind"] == "seeded" and j["finished"]]
    judged = [j for j in seeded if j["caught"] is not None]
    clean = [j for j in judgements.values() if j["kind"] == "clean" and j["finished"]]
    costs = [float(r["cost_usd"]) for r in records.values() if r.get("cost_usd") is not None]
    finished = {j["case"] for j in judgements.values() if j["finished"]}
    finished_costs = [
        float(r["cost_usd"])
        for case, r in records.items()
        if case in finished and r.get("cost_usd") is not None
    ]
    unfinished = Counter(
        f"{j['outcome']}: {records[j['case']].get('reason') or '-'}"
        for j in judgements.values()
        if not j["finished"]
    )
    versions: dict[str, set[str]] = {"model": set(), "prompt": set(), "sdk": set(), "cli": set()}
    for record in records.values():
        versions["model"].update(record.get("served_models") or [record.get("model", "")])
        versions["prompt"].add(str(record.get("prompt_version", "")))
        versions["sdk"].add(str(record.get("sdk_version", "")))
        versions["cli"].add(str(record.get("cli_version", "")))
    return Report(
        model=out.name,
        cases=len(records),
        catch=Rate(sum(1 for j in judged if j["caught"]), len(judged)),
        catch_must_fix=Rate(sum(1 for j in judged if j["caught_must_fix"]), len(judged)),
        catch_strict=Rate(
            sum(1 for j in judged if j["caught"]),
            len(judged) + sum(1 for j in judgements.values() if j["kind"] == "seeded" and not j["finished"]),
        ),
        clean_failed=Rate(sum(1 for j in clean if j["outcome"] == "fail"), len(clean)),
        false_alarms=Mean(tuple(float(j["unmatched_alarms"]) for j in clean)),
        extra_alarms=Mean(tuple(float(j["unmatched_alarms"]) for j in judged)),
        cost=Mean(tuple(finished_costs), "$"),
        review_usd=round(sum(costs), 6),
        judge_usd=round(sum(float(j.get("judge_cost_usd") or 0.0) for j in judgements.values()), 6),
        unfinished=dict(sorted(unfinished.items())),
        unjudged=sorted(j["case"] for j in seeded if j["caught"] is None),
        not_judged=sorted(set(records) - set(judgements)),
        hand_check=[j for j in judged if j.get("hand_check")],
        versions={k: sorted(v - {""}) for k, v in versions.items()},
    )


def render(report: Report) -> str:
    lines = [
        f"# Eval report: {report.model}",
        "",
        f"Cases reviewed: {report.cases}. Versions: "
        + "; ".join(f"{k} {', '.join(v) or '-'}" for k, v in report.versions.items()),
        "",
        "| Metric | Value |",
        "|---|---|",
        f"| Catch rate, any severity (finished seeded cases) | {report.catch} |",
        f"| Catch rate, must-fix only (would block) | {report.catch_must_fix} |",
        f"| Catch rate, unfinished runs counted as misses | {report.catch_strict} |",
        f"| Clean changes failed | {report.clean_failed} |",
        f"| False alarms per clean review (must-fix and should-fix) | {report.false_alarms} |",
        f"| Other alarms per seeded review (findings not on the seeded bug) | {report.extra_alarms} |",
        f"| Cost per finished review, recomputed | {report.cost} |",
        f"| Spend: reviews + judge (current results) | ${report.review_usd:.4f} + "
        f"${report.judge_usd:.4f} |",
        "",
        "Unfinished runs (not counted as misses): "
        + (", ".join(f"{k} x{v}" for k, v in report.unfinished.items()) or "none"),
        "",
        "Unjudged (the judge gave no valid verdict): " + (", ".join(report.unjudged) or "none"),
    ]
    if report.not_judged:
        lines += ["", "Reviewed but not judged yet: " + ", ".join(report.not_judged)]
    lines += ["", "## Judgements to check by hand", ""]
    if not report.hand_check:
        lines.append("None flagged.")
    for j in report.hand_check:
        matched: dict[str, Any] = j.get("matched") or {}
        more = len(j.get("matched_indices") or []) - 1
        title = str(matched.get("title", "(none)")) + (f" (and {more} more)" if more > 0 else "")
        lines += [
            f"- **{j['case']}**: caught = {j['caught']} ({j['matched_by']}); "
            f"line hint = {bool(j['line_hints'])}",
            f"  - bug: {j['bug']}",
            f"  - finding: {title}",
            f"  - judge: {j['reason']}",
        ]
    return "\n".join(lines) + "\n"
