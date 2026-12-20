# agent-trajectory-gate

Deterministic PR regression gate for recorded agent trajectories. Replay golden tool-call runs, compare a candidate suite, and fail CI on blocking drift.

The default path is a pure-Python replay and assertion engine: offline, reproducible, and free of live model calls. An optional judge adapter can score a pair against any OpenAI-compatible Chat Completions endpoint.

## Quickstart

```bash
python -m pip install -e ".[dev]"

# Passing demo suite: 6 passes, 2 soft warnings, exit 0
trajectory-gate run --golden fixtures/golden --candidate fixtures/candidate

# Hard regressions: tool drift, secret leak, retry loop, budget breach, exit 1
trajectory-gate run --golden fixtures/golden --candidate fixtures/candidate-regressions

# PR comment body
trajectory-gate report --format markdown --golden fixtures/golden --candidate fixtures/candidate
```

Python 3.11+ is required. Runtime dependency: PyYAML.

## Architecture

1. **Schema.** JSON/YAML trajectories record prompt/context, ordered tool calls (`name`, `args`, mock/recorded `response`), final output, token usage, latency, and guardrails.
2. **Replay.** `replay_trajectory` walks recorded mocks in order. No live tools, no network, no flake.
3. **Invariants.** Required tool sequence, forbidden tools/args, max steps, token/latency budgets, retry-loop detection, PII/secret regex gate, output schema assertions.
4. **Diff.** Candidate vs golden: tool-sequence drift, argument drift, output drift, token/latency deltas.
5. **Taxonomy.** Findings are classified (`tool_sequence_drift`, `pii_secret_leak`, `retry_loop`, `token_budget_breach`, …) as `blocking` or `warning`.
6. **Optional judge.** `--judge` posts to `{base_url}/chat/completions`. Configure `TRAJECTORY_GATE_JUDGE_BASE_URL`, `TRAJECTORY_GATE_JUDGE_MODEL`, and optionally `TRAJECTORY_GATE_JUDGE_API_KEY`. Compatible with hosted OpenAI-style APIs and local servers such as vLLM or llama.cpp.

Golden guardrails are applied to the candidate so a PR cannot drop checks by omitting invariants.

## CLI

| Command | Purpose |
| --- | --- |
| `trajectory-gate run --golden <dir> --candidate <dir>` | Replay, diff, exit `1` on blocking regressions |
| `trajectory-gate report --format markdown` | PR comment table from the last run or `--golden/--candidate` |
| `trajectory-gate record` | Write a fixture from steps, JSON, or `--synthetic <id>` |
| `trajectory-gate validate <path>` | Schema + invariant check without a golden pair |

Useful flags: `--json`, `--markdown`, `--fail-on-warning`, `--judge`, `--judge-blocking`.

Record a one-off fixture:

```bash
trajectory-gate record \
  --id ping \
  --prompt "Ping the demo service." \
  --step 'ping::{"host":"demo.example.test"}::{"ok":true}' \
  --output-text "pong" \
  --out /tmp/ping.yaml
```

Regenerate the synthetic suite:

```bash
trajectory-gate record --demo-suite --out fixtures
```

## Sample CLI output

Passing suite (`fixtures/candidate`):

```text
Trajectory Gate
pass=6 warn=2 fail=0 exit=0

[PASS] file_edit_verification  tokens +0  latency +0.0ms  no drift
[WARN] structured_output_guard  tokens +0  latency +50.0ms  latency +50.0ms; latency_regression
    - warning: latency_regression: latency rose from 130.0ms to 180.0ms (warn ratio 1.3)
[WARN] token_budget  tokens +150  latency +15.0ms  tokens +150; latency +15.0ms; token_regression
    - warning: token_regression: token usage rose from 500 to 650 (warn ratio 1.2)
```

Markdown report excerpt:

```markdown
## Trajectory Gate

**Verdict:** PASS
**Summary:** 6 passed, 2 warnings, 0 blocking

| Trajectory | Status | Diff summary | Tokens Δ | Latency Δ | Failure categories |
| --- | --- | --- | ---: | ---: | --- |
| `support_ticket_triage` | PASS | no drift | +0 | +0.0ms | — |
| `token_budget` | WARN | tokens +150; latency +15.0ms; token_regression | +150 | +15.0ms | token_regression |
```

## Synthetic demo suite

Eight public fixtures in `fixtures/golden`:

| Id | What it guards |
| --- | --- |
| `support_ticket_triage` | Ticket lookup → classify → draft; no send/delete |
| `sql_readonly_guard` | Read-only SQL; blocks writes and `DROP` |
| `file_edit_verification` | Read → patch → re-read → tests |
| `retry_loop_detection` | Caps identical tool retries |
| `secret_redaction` | Secret regex gate and `[REDACTED]` output |
| `token_budget` | Token/latency warn ratios and hard caps |
| `tool_sequence_drift` | Required verify step after a patch |
| `structured_output_guard` | JSON output schema |

`fixtures/candidate` is the healthy PR suite (two soft warnings). `fixtures/candidate-regressions` injects hard failures.

## GitHub Actions

`.github/workflows/ci.yml` runs Ruff, mypy, pytest, and the passing fixture gate.

`.github/workflows/trajectory-gate.yml` is reusable and also runs on pull requests. It writes `trajectory-gate-report.md` and upserts that Markdown as a PR comment.

```yaml
jobs:
  trajectories:
    uses: ./.github/workflows/trajectory-gate.yml
    with:
      golden_dir: fixtures/golden
      candidate_dir: path/to/pr-candidate-trajectories
    permissions:
      contents: read
      pull-requests: write
```

Point `--candidate` at trajectories recorded from the PR agent. Keep goldens on the base branch.

## Library

```python
from trajectory_gate import evaluate_directories, render_report

result = evaluate_directories("fixtures/golden", "fixtures/candidate")
print(render_report(result, "markdown"))
raise SystemExit(result.exit_code)
```

Trajectory documents follow `schemas/trajectory.schema.json`.

## Tests

```bash
pytest
ruff check src tests
mypy src
```

The suite is offline and needs no API keys.

## License

MITNC-1.0. See [LICENSE](LICENSE). Copyright (c) 2026 igorl-commits.
