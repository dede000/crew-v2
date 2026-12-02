# Eval report: claude-opus-5-5

Cases reviewed: 12. Versions: model claude-opus-5-5; prompt 78cd64a45854; sdk 0.2.189; cli 2.1.332

| Metric | Value |
|---|---|
| Catch rate, any severity (finished seeded cases) | 5/7 = 71% (95% CI 36% to 92%) |
| Catch rate, must-fix only (would block) | 3/7 = 43% (95% CI 16% to 75%) |
| Catch rate, unfinished runs counted as misses | 5/7 = 71% (95% CI 36% to 92%) |
| Clean changes failed | 0/5 = 0% (95% CI 0% to 43%) |
| False alarms per clean review (must-fix and should-fix) | 0.20 (95% CI 0.00 to 0.60, n = 5) |
| Other alarms per seeded review (findings not on the seeded bug) | 0.43 (95% CI 0.14 to 0.86, n = 7) |
| Cost per finished review, recomputed | $0.1977 (95% CI $0.1528 to $0.2458, n = 12) |
| Spend: reviews + judge (current results) | $2.3726 + $0.0821 |

Unfinished runs (not counted as misses): none

Unjudged (the judge gave no valid verdict): none

## Judgements to check by hand

- **black-5627**: caught = True (judge); line hint = False
  - bug: In preview style, the loop in visit_dictsetmaker that steps through a dict value's paren layers to wrap the innermost expression in invisible parens also steps through visible parens that the value needs (around a tuple, a walrus or a yield) when the key contains an operator. Those parens are then removed, so Black emits invalid code such as {name + "_range": lo, hi} and fails with an internal error.
  - finding: Unwrap loop strips required parens (tuple, generator, one-tuple) when the key has delimiters (and 1 more)
  - judge: Finding 0 describes the seeded defect: when the key has delimiters, the unwrap loop goes through required visible parens (tuple, generator, one-tuple) and strips them, producing invalid code; finding 2 points to the missing test for that same paren-stripping bug, while finding 1 is about an unrelated preview-gating issue.
- **mypy-22203**: caught = True (judge); line hint = True
  - bug: The change picks the free-threaded code paths for int attributes (the getter, the setter, and attribute loads and stores in emitted functions) with the module constant IS_FREE_THREADED, which says whether the Python running mypyc is a free-threaded build, instead of the target Python the code is compiled for (emitter.target_python.free_threaded). The generated C then follows the host interpreter, not the target: compiling for a regular target from a free-threaded host, or the reverse, emits the wrong attribute access code, and mypyc's own code generation tests, which set the target, fail.
  - finding: `IS_FREE_THREADED` is never defined or imported, so codegen crashes (and 1 more)
  - judge: Findings 0 and 1 flag the IS_FREE_THREADED checks in the int-attribute getter/setter and in the attribute load/store code, and both fix them with target_python.free_threaded (finding 0 also says the check should follow the target, not the host); finding 2 is a separate test-import issue.
