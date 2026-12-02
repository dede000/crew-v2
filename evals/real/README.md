# The real-regression eval set

A third public set for the reviewer ([0017](../../docs/decisions/0017-a-public-set-of-real-regressions.md)). The two synthetic sets, [`evals/public/`](../public/README.md) and [`evals/hard/`](../hard/README.md), are floors: Haiku 5.5, Sonnet 5.5 and Opus 5.5 clear both alike. This set is made of real bugs, so it can test whether models differ on real code.

**Status: stopped at the probe.** 7 seeded cases and 5 with no known defect, built from frozen lists. The probe did not pass 0017's gate, so the full set (30 and 20) was not built. Each model caught 3 of the 7 at should-fix or above, and the differences between Haiku and Opus were no larger than between two Haiku runs ([results](../results/2026-12-02-real-probe/README.md)).

## What a case is

- **A seeded case** is a regression that got past review in a public Python project. The change that introduced the bug and the later fix that names it as the cause were both merged after 1 August 2026, a month past the models' stated training cutoff. The reviewer sees the change against its own base, with the change's own description as the issue, and never sees the fix.
- **A case with no known defect** is a change from the same projects, merged in August or September 2026, that no later pull request blames or reverts. It is not proven clean, so an alarm on one is read by hand before it is called false.
- **`case.toml`** names the upstream repository, its licence, the base and head commits, and both pull requests. A seeded case also has the bug: where the fix changes the code (a hint for the judge) and a description written by hand from the fix. No upstream code is copied here. Each run fetches the projects and pins them by commit.
- **`witness.json`** (seeded cases) records the fix's tests that fail on the change and pass with the fix's code, the pytest arguments that ran them, each test's outcome on the change's base, and how the change was shown to have introduced the bug: a witness test passing on the base, or git blame showing the change wrote the lines the fix rewrites.

## The files that make it

| File | What it holds |
|---|---|
| `find_candidates.py` → `candidates.json` | Every pull request since the cutoff line that a search for regression wording finds, paired with each pull request it names, and the rule each pair passes or fails. |
| `find_clean.py` → `clean_candidates.json` | Every pull request merged in August and September 2026 in the same projects, and the rule each one passes or fails. |
| `author.py` | Takes accepted pairs in order, proves each bug with its witness, and writes the cases. A pair that fails a step is dropped with that step (`authoring.json`, `authoring_clean.json`). |
| `descriptions.toml` | The bug descriptions, written by hand, and the bug's place where the fix's first changed lines miss it. |
| `reviewer.toml` | The reviewer config for every case, since the projects have none. |

`tests/test_evals_real_set.py` checks that every case comes from the frozen lists and is complete. It needs no network; the witnesses are checked by `author.py`, which needs git, the GitHub CLI and uv, and installs each project's test dependencies as they were on the change's merge date.

## Running it

```sh
uv run crew-v2 eval run --set evals/real --out results                     # prints the worst case, runs nothing
uv run crew-v2 eval run --set evals/real --out results --model claude-haiku-5-5 --live --max-run-usd 1 --max-sweep-usd 2
```

A run clones each project once into `~/.cache/crew-v2/repos` (or `CREW_V2_EVAL_CACHE`).

## Cases and attribution

The code these cases point at belongs to its projects and is used under their licences. Published run records quote it.

| Case | Kind | Project | Licence | Change | Fix |
|---|---|---|---|---|---|
| `black-5287` | no known defect | [psf/black](https://github.com/psf/black) | MIT | [#5287](https://github.com/psf/black/pull/5287) | - |
| `black-5610` | seeded | [psf/black](https://github.com/psf/black) | MIT | [#5610](https://github.com/psf/black/pull/5610) | [#5626](https://github.com/psf/black/pull/5626) |
| `black-5627` | seeded | [psf/black](https://github.com/psf/black) | MIT | [#5627](https://github.com/psf/black/pull/5627) | [#5710](https://github.com/psf/black/pull/5710) |
| `mypy-21764` | no known defect | [python/mypy](https://github.com/python/mypy) | MIT | [#21764](https://github.com/python/mypy/pull/21764) | - |
| `mypy-22203` | seeded | [python/mypy](https://github.com/python/mypy) | MIT | [#22203](https://github.com/python/mypy/pull/22203) | [#22217](https://github.com/python/mypy/pull/22217) |
| `packaging-1356` | no known defect | [pypa/packaging](https://github.com/pypa/packaging) | Apache-2.0 OR BSD-2-Clause | [#1356](https://github.com/pypa/packaging/pull/1356) | - |
| `pytest-14791` | no known defect | [pytest-dev/pytest](https://github.com/pytest-dev/pytest) | MIT | [#14791](https://github.com/pytest-dev/pytest/pull/14791) | - |
| `sympy-30882` | seeded | [sympy/sympy](https://github.com/sympy/sympy) | BSD-3-Clause | [#30882](https://github.com/sympy/sympy/pull/30882) | [#30986](https://github.com/sympy/sympy/pull/30986) |
| `tox-4281` | seeded | [tox-dev/tox](https://github.com/tox-dev/tox) | MIT | [#4281](https://github.com/tox-dev/tox/pull/4281) | [#4367](https://github.com/tox-dev/tox/pull/4367) |
| `tox-4532` | seeded | [tox-dev/tox](https://github.com/tox-dev/tox) | MIT | [#4532](https://github.com/tox-dev/tox/pull/4532) | [#4541](https://github.com/tox-dev/tox/pull/4541) |
| `xarray-11489` | no known defect | [pydata/xarray](https://github.com/pydata/xarray) | Apache-2.0 | [#11489](https://github.com/pydata/xarray/pull/11489) | - |
| `xarray-11696` | seeded | [pydata/xarray](https://github.com/pydata/xarray) | Apache-2.0 | [#11696](https://github.com/pydata/xarray/pull/11696) | [#11900](https://github.com/pydata/xarray/pull/11900) |
