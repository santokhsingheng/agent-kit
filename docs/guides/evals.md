# Evals

Evals answer the question offline tests can't: **does the agent behave correctly with the real model?** Run them whenever you change instructions, tools, model or effort, and on a schedule to catch drift.

## Anatomy

```mermaid
flowchart LR
    cases[("cases.jsonl")] --> suite["EvalSuite"]
    agent["Agent"] --> suite
    suite -- "case × trial<br/>(concurrent)" --> run["agent.run(prompt)"]
    run --> graders["Graders"]
    graders --> report["EvalReport<br/><small>pass rate · score · cost · latency</small>"]
    report --> md["report.md"]
    report --> json["report.json"]
    report --> gate{{"--min-pass-rate"}}
```

A **case** is a prompt plus **graders**. A case passes when every grader passes. Its score is the mean of the grader scores.

## Writing cases

Keep cases in JSONL next to the agent, one case per line:

```json title="evals/cases.jsonl"
{"id": "outage-enterprise", "tags": ["outage"], "prompt": "Account ACME-001: our whole team gets 503 errors on login since 9am.", "expect": {"tool_called": ["lookup_account"], "output": {"category": "outage", "priority": "p1"}, "max_turns": 6}}
{"id": "how-to-export", "tags": ["how_to"], "prompt": "How do I export my reports to CSV?", "expect": {"output": {"category": "how_to"}, "tool_not_called": ["lookup_account"]}}
```

Every case also gets an implicit `no_error` grader. The full format is in [Eval case format](../reference/eval-cases.md).

### Good cases

- **Representative.** Draw on real task shapes (with synthetic data), not only the easy path.
- **Edge cases.** Missing IDs, ambiguous requests, things the agent should refuse or escalate.
- **One behaviour per case.** It makes failures easy to read.
- **Tagged.** Tags give per-category pass rates, such as "outage 100%, billing 60%".
- **Synthetic data only.** Never copy production records into cases.

## Graders

Prefer deterministic graders. Use the LLM judge only for qualities code can't check.

| Grader | `expect` key | Passes when |
|---|---|---|
| `no_error()` | always on | The run finished without error |
| `contains(*s)` | `contains` | Every string appears in the text (case-insensitive) |
| `not_contains(*s)` | `not_contains` | No string appears |
| `matches(regex)` | `regex` | The regex matches the text |
| `tool_called(*names)` | `tool_called` | Every tool was called |
| `tool_not_called(*names)` | `tool_not_called` | No listed tool was called |
| `field_equals({...})` | `output` | Structured-output fields match; dotted keys reach nested fields. Partial credit in the score. |
| `max_cost(usd)` | `max_cost_usd` | Run cost is at or under the limit |
| `max_turns(n)` | `max_turns` | Turn count is at or under the limit |
| `llm_judge(rubric)` | `judge` | A judge model says the response meets the rubric |

### LLM judge

The judge is a tool-less agent that returns `{reasoning, score, passed}` as structured output. By default it uses the same provider and model as the agent under test. Pass your own `judge=Agent(...)` to change that.

Write rubrics as concrete, checkable statements:

| Weak | Strong |
|---|---|
| "Good summary" | "The summary says a customer can see another customer's invoices and flags it as a data exposure." |

### Custom graders

A grader is any function `(case, result) -> Grade`, sync or async:

```python
from agent_kit import EvalCase, Grade

def cites_ticket_id(case, result):
    ok = case.metadata["ticket_id"] in result.text
    return Grade("cites_ticket_id", ok, detail="" if ok else "ticket id missing")

EvalCase("t-1", "Summarise ticket T-88", [cites_ticket_id], metadata={"ticket_id": "T-88"})
```

## Running

### From the CLI

```bash
agent-kit eval examples.ticket_triage:build_agent \
  --cases examples/ticket_triage/evals/cases.jsonl \
  --trials 3 --concurrency 4 --min-pass-rate 0.9
```

```text
Running 6 case(s) x 3 trial(s) on claude-opus-5-6 - each case is a billed model run.
ticket_triage [ticket-triage @ claude-opus-5-6]: 17/18 passed (94%), mean score 0.97, cost $0.4120, p50 5.8s
Report: eval-reports/ticket_triage-20261230-141502.md
```

The output above is illustrative. All flags are listed in the [CLI reference](../reference/cli.md).

### From Python

```python
from agent_kit import EvalSuite, load_cases

suite = EvalSuite("triage", load_cases("evals/cases.jsonl"))
report = await suite.run(agent, concurrency=4, trials=3)

print(report.summary())
print(report.by_tag())          # {"outage": 1.0, "billing": 0.67}
report.save("eval-reports/")    # .md and .json
report.assert_pass_rate(0.9)    # raises with the failing case IDs
```

`suite.filter("outage")` runs one tag. A crashed run counts as a failed case with the error recorded; it doesn't stop the suite.

## Reading reports

The Markdown report has a summary line, pass rates by tag, and one row per case and trial, with the failing graders' details:

| case | trial | pass | score | cost | latency | detail |
|---|---|---|---|---|---|---|
| outage-enterprise | 1 | ✅ | 1.00 | $0.0241 | 6.1s | |
| billing-double-charge | 2 | ❌ | 0.50 | $0.0198 | 4.9s | field_equals: got {'category': 'other'}, want {'category': 'billing'} |

The JSON report holds the same data plus each case's output and tool calls, so you can compare runs over time.

## Trials and flakiness

Model behaviour varies from run to run. A case that passes once can fail one time in five. Use `--trials 3` or more when you're comparing changes, and treat a case that passes some trials and fails others as a real bug: tighten the instructions or tool descriptions until it passes reliably.

## Comparing changes

1. Run the suite on the current version and save the report.
2. Make **one** change: instructions, a tool description, the model or the effort level.
3. Run again with the same cases and trials.
4. Keep the change only if the pass rate holds or improves *and* cost per case is acceptable.

## In CI

```yaml title=".github/workflows/evals.yml"
on:
  workflow_dispatch:
  schedule: [{cron: "0 6 * * *"}]
jobs:
  evals:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with: {python-version: "3.12"}
      - run: pip install -e .
      - run: agent-kit eval examples.ticket_triage:build_agent --cases examples/ticket_triage/evals/cases.jsonl --trials 3 --min-pass-rate 0.9
        env:
          ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY }}
      - uses: actions/upload-artifact@v4
        if: always()
        with: {name: eval-reports, path: eval-reports/}
```

`--min-pass-rate` makes the command exit with code 1 below the threshold, which fails the job.
