# Build prompt for a coding agent (Claude Code, Codex or similar)

Paste the block below into the agent at the repository root. It works for one session per track or for a single agent building in order. Keep the docs as the contract: the agent implements them and does not redesign them.

```text
You are implementing the Atlas Retail Python BI project in this repository.

READ FIRST, in this order, and treat them as the contract:
  docs/06-data-contracts-and-quality.md   (IDs, schemas, anomalies, reason-code precedence, money, quality gate, manifests)
  docs/02-architecture-and-design.md      (layout, abstractions, run lifecycle, concurrency)
  docs/07-analytics-and-dashboard-spec.md (FilterSpec, KPIs, OLAP, pages, acceptance demo)
  docs/03-technology-and-setup.md         (stack, pyproject, config, commands)
  docs/04-delivery-operations-and-open-decisions.md (ADRs, test matrix)
  docs/01-implementation-roadmap.md       (order of work)
  Advanced_Python_BI_Master_Project.pdf    (the brief; wins over the docs if they truly conflict - report any conflict)

RULES
- Python 3.12, src layout, package `retail_bi`. All money is int64 centimes, discounts are basis points, half-up at line level. Never use float for persisted money.
- Every business rule is a pure typed function, tested with pytest. The CLI, Prefect and Streamlit are thin shells.
- Extract all source columns as strings; type them in transform. Every raw sales line gets exactly one outcome; the reconciliation identity is a CRITICAL check.
- Each run writes a NEW DuckDB file; publish = atomic os.replace of warehouse/current.json, under WriterLock.
- The dashboard never computes a KPI itself; it calls retail_bi.analytics.
- No bare except, no swallowed errors, no absolute paths, no secrets, no invented numbers (benchmarks and insights come from real runs).
- If a detail is unspecified, choose the simplest option consistent with the docs, add an ADR row in docs/04, and continue. Ask only if it blocks safe implementation.

WORK LOOP (one roadmap step at a time)
1. State the step and the files you will touch.
2. Write or extend the tests first, against tests/fixtures/mini (hand-computed expectations) or the generator oracle.
3. Implement until `pytest -q`, `ruff check .` and `mypy src` pass. Paste the real command output.
4. Update the README/docs if behaviour or commands changed. Commit with a message naming the step.

DEFINITION OF DONE
A fresh clone runs: install → generate_data → serve_api → `retail-bi run` (dirty) → pytest → streamlit → prefect serve,
and passes the acceptance demo in docs/07 §6, including the controlled failure with the corrupt dataset.
```
