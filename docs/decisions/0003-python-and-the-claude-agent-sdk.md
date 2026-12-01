# 0003 Python and the Claude Agent SDK

- Status: decided
- Date: 2026-12-01
- Amended: 2026-12-01, after a design audit

## Context
The Agent SDK exists for TypeScript and Python, with no documented feature gap that matters here. The first consumer is a TypeScript project, but the service reads a repository as text and talks to it only through GitHub.

The Python SDK needs no Node; its Linux wheel is about 178 MB. Releases are frequent. A hook that raises lets the tool call continue unless `on_failure='block'` is set, which needs 0.2.177 or later (0007). The cost each run reports comes from a price table bundled with the SDK, which can drift.

## Decision
Python, on a current release, with `uv` for dependencies, `ruff` for lint and format, `pyright` for types and `pytest` for tests.

The SDK version is pinned in the lockfile, at 0.2.177 or later. Every install, in CI and in the review workflow, uses `uv sync --locked`. An SDK upgrade is a deliberate change, and the SDK version is named in every run record, because the review bar belongs to one model, prompt and SDK version (0008).

## Alternatives rejected
- **TypeScript.** The same language as the first consumer, but that brings no technical gain. The owner prefers Python and must be able to explain the core unaided (0011), and evaluation tooling is Python-first.
- **A vendor-hosted agent runtime.** No sandbox to operate, but a different API from the Agent SDK, so less of the experience the project is for.
- **A floating SDK version.** Less upkeep, but an older release would let a failing hook through, and an unnoticed upgrade could change the reviewer's behaviour or its cost figures after the bar was met.

## Consequences
- The consumer and the service use different toolchains; nothing is shared between them except GitHub.
- No Node setup in the workflows. The uv store is cached, since the wheel is large.
- Install time on a hosted runner is not known yet; step 1 CI measures it.
- Cost is recomputed from tokens with the service's own price table, not taken from the SDK's figure (0009).
