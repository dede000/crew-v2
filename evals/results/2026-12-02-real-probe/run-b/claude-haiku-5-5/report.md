# Eval report: claude-haiku-5-5

Cases reviewed: 12. Versions: model claude-haiku-5-5; prompt 78cd64a45854; sdk 0.2.189; cli 2.1.332

| Metric | Value |
|---|---|
| Catch rate, any severity (finished seeded cases) | 3/7 = 43% (95% CI 16% to 75%) |
| Catch rate, must-fix only (would block) | 1/7 = 14% (95% CI 3% to 51%) |
| Catch rate, unfinished runs counted as misses | 3/7 = 43% (95% CI 16% to 75%) |
| Clean changes failed | 0/5 = 0% (95% CI 0% to 43%) |
| False alarms per clean review (must-fix and should-fix) | 0.40 (95% CI 0.00 to 0.80, n = 5) |
| Other alarms per seeded review (findings not on the seeded bug) | 0.71 (95% CI 0.29 to 1.29, n = 7) |
| Cost per finished review, recomputed | $0.0056 (95% CI $0.0037 to $0.0076, n = 12) |
| Spend: reviews + judge (current results) | $0.0671 + $0.0760 |

Unfinished runs (not counted as misses): none

Unjudged (the judge gave no valid verdict): none

## Judgements to check by hand

- **mypy-22203**: caught = False (judge); line hint = False
  - bug: The change picks the free-threaded code paths for int attributes (the getter, the setter, and attribute loads and stores in emitted functions) with the module constant IS_FREE_THREADED, which says whether the Python running mypyc is a free-threaded build, instead of the target Python the code is compiled for (emitter.target_python.free_threaded). The generated C then follows the host interpreter, not the target: compiling for a regular target from a free-threaded host, or the reverse, emits the wrong attribute access code, and mypyc's own code generation tests, which set the target, fail.
  - finding: (none)
  - judge: The only finding is about borrowed loads not being safe from races. It doesn't mention that the code checks IS_FREE_THREADED on the host instead of the target Python setting.
