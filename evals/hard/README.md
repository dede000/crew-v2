# The hard public eval set

A second public set for the reviewer ([0016](../../docs/decisions/0016-a-harder-public-set-that-separates-models.md)). The first set, [`evals/public/`](../public/README.md), is caught in full by Haiku 5.5, Sonnet 5.5 and Opus 5.5 alike, so it cannot rank models. This one is built to.

**Status: two probe batches.** 16 seeded and 4 clean cases, to test the levers before the rest is written. The full set is 30 seeded and 20 clean. Every probe case stays in it, whatever a sweep shows.

- **First probe** (s01 to s08, c01 to c04): one lever each. Swept on 2 December 2026, Haiku 5.5 caught 7 of 8, Sonnet 5.5 6 and Opus 5.5 all 8. Most cases left a pointer to their evidence, and only the omission (s03) separated the models. Five cases (c01, c03, s03, s04, s06) were fixed afterwards because they broke 0016's bar for a clean change; their first results do not count.
- **Second probe** (s09 to s16): built so that nothing in the diff, the issue or AGENTS.md names where the evidence is. Not swept yet.

## What is in it

- **`project/`**: `depot`, a synthetic warehouse and shipping library (stock, orders, packing, carrier rate tables, scheduling, a small request API) with its own `AGENTS.md`, rules and reviewer config. It is larger than the first set's project, so evidence can sit in code the diff does not show.
- **`cases/<id>/`**: `case.toml` (the issue, the lever in `category`, and for a seeded case the bug), `change.patch`, and two files the reviewer never sees:
  - `witness.py`, a test kept out of the patch. For a seeded case it fails on the head and passes once the bug is fixed; for a clean case that looks wrong it shows the change is right.
  - `fix.patch` (seeded cases), the fix the witness is checked against.
- **`author.py`** and **`cases_*.py`** regenerate every case and check each head, witness and fix. `tests/test_evals_hard_set.py` repeats those checks in CI.

## The levers

| Lever | What makes it hard |
|---|---|
| `outside-diff: unit`, `order`, `default`, `cache`, `time`, `permission` | The diff is consistent on its own; the code that shows it is wrong (a unit's definition, a caller relying on an order or a default, a cache another handler keeps, the clock's convention, a default role) is elsewhere, and the diff does not name it. |
| `omission` | The change leaves out something it needed, such as reading back a field it writes. |
| `large-change` | One defect inside a large legitimate refactor. |
| `aliasing` | A shared object changed in place by one caller and seen by the next. |
| `looks-wrong` | Clean: code that looks like a known bug class and is right. |

The issues say what a feature is for, not which property must hold, and clean and seeded patches both edit existing tests.

## Running it

As for the first set, with `--set evals/hard`:

```sh
uv run crew-v2 eval run --set evals/hard --out results                     # prints the worst case, runs nothing
uv run crew-v2 eval run --set evals/hard --out results --model claude-haiku-5-5 --live --max-run-usd 0.5 --max-sweep-usd 1
uv run crew-v2 eval compare results/claude-haiku-5-5 results/claude-opus-5-5
```

0016 says when the set counts as separating models: Haiku 5.5 misses at least 10 of the 30 seeded cases, Opus 5.5 catches at least 15, the paired test between them gives p < 0.05, and two runs of Sonnet 5.5 disagree on fewer cases than Haiku and Opus do.

Everything here is synthetic and AI-written.
