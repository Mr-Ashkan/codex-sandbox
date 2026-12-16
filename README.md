# TraceCheck · AI Agent Sandbox

[![Check traces](https://github.com/Mr-Ashkan/codex-sandbox/actions/workflows/ci.yml/badge.svg)](https://github.com/Mr-Ashkan/codex-sandbox/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-6ee7bf)](LICENSE)

An offline regression checker for agent workflows. Did the research assistant
read a source before citing it? Did the coding team reach review before testing?
TraceCheck checks the recorded steps, time and spend against an explicit policy.
It never calls a model or replays tools.

## Run a check

Python 3.11+ is enough. No packages, keys or network required.

```sh
git clone https://github.com/Mr-Ashkan/codex-sandbox.git
cd codex-sandbox
python -m tracecheck examples/agentforge-policy.json examples/agentforge-run.json
```

```text
PASS  one-revision
1/1 passed
```

Now try an intentionally failing batch:

```sh
python -m tracecheck examples/search-policy.json examples/search-runs.json
```

```text
PASS  grounded
FAIL  skipped-reading
      missing: read
      forbidden: publish
      duration_ms: 4210 > 4000
      cost_usd_micros: 22200 > 20000
1/2 passed
```

Add `--json` for machine-readable results. Exit codes: **0** all pass,
**1** at least one check failed, **2** input or policy error.

## Evaluate a workflow

Provide one JSON object or a non-empty array. Each run has an `id`, a
`status` (only `completed` passes), an ordered list of `steps`, and integer
`duration_ms`. Costs are optional non-negative integer millionths of a US dollar:
20,000 micros = $0.02. See [the example runs](examples/search-runs.json).

| Policy field | Rule |
| --- | --- |
| `required_order` | Required non-empty sequence. Extra steps are allowed. Repeated requirements need separate occurrences. |
| `forbidden` | Fail if any of these names appear, even if the run succeeded. |
| `max_steps` | Upper bound on total steps, including retries. |
| `max_duration_ms` | Upper bound on elapsed milliseconds. |
| `max_cost_usd_micros` | Upper bound on reported spend. Missing spend fails this check. |

Matching is case-sensitive. All limits are inclusive. Unknown policy fields
are errors. A trace can demonstrate recorded behavior, not answer quality or
the completeness of the underlying logging.

### Use [AgentForge](https://github.com/Mr-Ashkan/AgentForge) directly

With a local AgentForge server running, copy a completed run ID from
`GET /api/runs`. In a POSIX shell:

```sh
curl -fsS http://127.0.0.1:8000/api/runs/RUN_ID | python -m tracecheck examples/agentforge-policy.json - --json
```

Use the **run detail**, not the downloadable source ZIP or the run list.
Adjacent events from the same role count as one visit. A return from Reviewer
to Developer counts as another visit. Elapsed seconds are rounded up to
milliseconds. Only the ID, status, elapsed time and role names are used.
Run details may contain project files and private prompts; keep them local.

### Use in Python

```python
from tracecheck import evaluate

report = evaluate(
    {"id": "test", "status": "completed", "steps": ["read", "cite"], "duration_ms": 50},
    {"required_order": ["read", "cite"], "max_duration_ms": 100},
)
assert report["passed"]
```

Run the test suite with `python -m unittest discover -s tests -v`.
See [LICENSE](LICENSE) for reuse terms.
