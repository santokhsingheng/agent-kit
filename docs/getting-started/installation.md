# Installation

## Install the package

```bash
git clone https://github.com/santokhsingheng/agent-kit
cd agent-kit
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

Optional extras:

| Extra | Adds | Install when |
|---|---|---|
| `dev` | pytest, pytest-asyncio, the OpenTelemetry SDK | You're developing or testing agents |
| `otel` | OpenTelemetry SDK and OTLP exporter | You're shipping traces to a backend |
| `docs` | MkDocs Material, mkdocstrings | You're building this documentation |

The `claude-agent-sdk` dependency bundles the Claude Code CLI, so there's nothing else to install.

??? tip "pip fails with `CERTIFICATE_VERIFY_FAILED`"
    Behind a TLS-inspecting corporate proxy, a fresh venv's pip may not trust the proxy's certificate. If another Python on the machine already works (for example conda's), install through that one into the venv:

    ```bash
    /path/to/working/pip --python .venv/bin/python install -e ".[dev]"
    ```

## Connect to Claude

Choose one provider. agent-kit reads credentials from each provider's standard chain and never stores secrets itself.

=== "Anthropic API"

    ```bash
    ant auth login   # or set ANTHROPIC_API_KEY
    ```

    `ant` is the Anthropic CLI: [quickstart](https://platform.claude.com/docs/en/cli-sdks-libraries/cli/quickstart).

=== "Amazon Bedrock"

    ```bash
    export AGENT_KIT_PROVIDER=bedrock
    export AGENT_KIT_AWS_REGION=us-west-2
    export AGENT_KIT_AWS_PROFILE=<approved-read-only-profile>
    ```

    The profile must have Bedrock invoke access. Use a read-only profile your organization has approved.

=== "Google Vertex AI"

    ```bash
    gcloud auth application-default login
    export AGENT_KIT_PROVIDER=vertex
    export AGENT_KIT_GCP_PROJECT_ID=<project-id>
    ```

=== "Microsoft Foundry"

    ```bash
    export AGENT_KIT_PROVIDER=foundry
    ```

    Then configure Foundry credentials as described in the Claude Code documentation for Microsoft Foundry.

## Check the installation

```bash
.venv/bin/pytest          # the offline suite needs no credentials
.venv/bin/agent-kit --help
```

Both should succeed. The one skipped test is the live smoke test; run it with `AGENT_KIT_LIVE=1 pytest -m live` once credentials are set. It makes one short, billed model call.

!!! info "Default model"
    agent-kit defaults to `claude-opus-5-6` at `medium` effort. Claude Opus 5.6 requires 30-day data retention. Under zero data retention, set `AGENT_KIT_MODEL=claude-opus-5-5`.

**Next:** [build your first agent](first-agent.md).
