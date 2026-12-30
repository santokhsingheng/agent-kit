# CLI

The `agent-kit` command is installed with the package.

```text
agent-kit {new,eval} ...
```

## `agent-kit new`

Scaffolds a new agent package with a spec, a placeholder tool, offline tests that pass as generated, a starter eval case and a README.

```bash
agent-kit new NAME [--dir PARENT]
```

| Argument | Default | Description |
|---|---|---|
| `NAME` | required | Agent name, such as `billing-assistant`. Hyphens become underscores in the package name. |
| `--dir` | `.` | The parent directory for the new package. |

The command refuses names that aren't valid Python identifiers (or are keywords such as `class`), and won't overwrite an existing directory.

```text
billing_assistant/
├── __init__.py
├── agent.py
├── tools.py
├── test_billing_assistant.py
├── evals/cases.jsonl
└── README.md
```

## `agent-kit eval`

Runs an eval suite against an agent and writes Markdown and JSON reports.

```bash
agent-kit eval TARGET --cases FILE [options]
```

| Argument | Default | Description |
|---|---|---|
| `TARGET` | required | `package.module:attr`. If `attr` is callable it's called with no arguments and must return an `Agent`; otherwise it must be an `Agent`. |
| `--cases` | required | Path to a [JSONL case file](eval-cases.md). |
| `--name` | the case file's grandparent directory | Suite name, used in the summary and report file names. |
| `--tag` | all cases | Run only cases with this tag. |
| `--concurrency` | `4` | Cases run in parallel. |
| `--trials` | `1` | Runs per case. Use 3 or more when comparing changes. |
| `--out` | `eval-reports` | Report directory. |
| `--min-pass-rate` | none | A fraction from 0 to 1. Exits with code 1 below it. |
| `--trace` | off | `console` or `otlp`: export traces for the eval runs. |

The command imports `TARGET` with the current directory on `sys.path`, so run it from your project root.

### Exit codes

| Code | Meaning |
|---|---|
| `0` | The suite ran, and the pass rate is at or above `--min-pass-rate` (or no threshold was set) |
| `1` | The pass rate is below `--min-pass-rate` |
| `2` | Invalid arguments |

!!! warning
    Each case × trial is a billed model run. The command prints the run count before it starts.
