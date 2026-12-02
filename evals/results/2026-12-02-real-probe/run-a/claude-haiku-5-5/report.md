# Eval report: claude-haiku-5-5

Cases reviewed: 12. Versions: model claude-haiku-5-5; prompt 78cd64a45854; sdk 0.2.189; cli 2.1.332

| Metric | Value |
|---|---|
| Catch rate, any severity (finished seeded cases) | 3/7 = 43% (95% CI 16% to 75%) |
| Catch rate, must-fix only (would block) | 1/7 = 14% (95% CI 3% to 51%) |
| Catch rate, unfinished runs counted as misses | 3/7 = 43% (95% CI 16% to 75%) |
| Clean changes failed | 0/5 = 0% (95% CI 0% to 43%) |
| False alarms per clean review (must-fix and should-fix) | 0.60 (95% CI 0.00 to 1.40, n = 5) |
| Other alarms per seeded review (findings not on the seeded bug) | 1.00 (95% CI 0.29 to 1.86, n = 7) |
| Cost per finished review, recomputed | $0.0068 (95% CI $0.0041 to $0.0100, n = 12) |
| Spend: reviews + judge (current results) | $0.0811 + $0.1002 |

Unfinished runs (not counted as misses): none

Unjudged (the judge gave no valid verdict): none

## Judgements to check by hand

- **black-5610**: caught = False (judge); line hint = True
  - bug: The change keeps code hidden by "# fmt: skip" on the line where the previous hidden code ends whenever there is no newline in its prefix (_continues_fmt_skip_line). The newline between two statements is in the first statement's NEWLINE token, not in the second's prefix, and it is hidden along with the first statement. Two consecutive statements that each hide code with "# fmt: skip" inside a bracket are therefore joined on one line ("foo(a  # fmt: skip" / ")bar(b  # fmt: skip"), so Black produces invalid code and fails with an internal error.
  - finding: (none)
  - judge: The only finding says `# fmt: off` blocks are wrongly included, which is a different problem from the seeded bug: missing-newline detection in `_continues_fmt_skip_line` joins two consecutive fmt:skip statements onto one line and produces invalid code.
- **mypy-22203**: caught = True (judge); line hint = True
  - bug: The change picks the free-threaded code paths for int attributes (the getter, the setter, and attribute loads and stores in emitted functions) with the module constant IS_FREE_THREADED, which says whether the Python running mypyc is a free-threaded build, instead of the target Python the code is compiled for (emitter.target_python.free_threaded). The generated C then follows the host interpreter, not the target: compiling for a regular target from a free-threaded host, or the reverse, emits the wrong attribute access code, and mypyc's own code generation tests, which set the target, fail.
  - finding: IS_FREE_THREADED is undefined; codegen raises NameError (and 1 more)
  - judge: Findings 0 and 1 flag the IS_FREE_THREADED checks for int attributes (getter, setter, loads and stores) and say to use the emitter's target_python.free_threaded instead; they wrongly call the name undefined rather than a host-build flag, but their fix is the right one.
- **sympy-30882**: caught = False (judge); line hint = True
  - bug: _monotonic_sign gains a derivative-based rule for univariate expressions that are not polynomials: when the derivative's sign is known and the value at the variable's bound has a sign, it concludes the whole expression keeps that sign. A derivative whose sign is known pointwise does not make the expression monotonic over the variable's domain when the expression is discontinuous there (for example a pole between consecutive integers, as for t/t**2 with t = 2n - 1 and n a nonnegative integer). The rule then infers wrong signs, so is_positive or is_nonnegative can be wrong.
  - finding: (none)
  - judge: No finding says that a derivative with a known sign does not make the expression monotonic when it is discontinuous (for example, has a pole), so wrong signs get inferred; findings 0 and 4 cover reachability and performance of the new branch instead.
- **tox-4532**: caught = False (judge); line hint = True
  - bug: The change lets an environment factor with a patch version (major.minor.patch) be read as a Python version even without an interpreter prefix. A dependency version in an environment name, such as django-3.2.25, is then taken as Python 3.2.25: "django-3.2.25" fails looking for that interpreter, and "py312-django-3.2.25" crashes with "conflicting factors". A patch version should count only after an interpreter name (py3.12.1, cpython-3.12.1).
  - finding: (none)
  - judge: Neither finding matches the seeded bug: once the change lands, a bare major.minor.patch factor such as a dependency version in "django-3.2.25" is read as a Python version, even without an interpreter prefix; finding 0 is about dot-stripping during name normalization and finding 1 is about how free-threaded specs are parsed.
