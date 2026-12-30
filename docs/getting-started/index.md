# Getting started

This section takes you from nothing to a working, tested agent.

<div class="grid cards" markdown>

-   **1. Installation**

    ---

    Install the package, sign in to a provider, and check the setup.

    [:octicons-arrow-right-24: Installation](installation.md)

-   **2. Your first agent**

    ---

    Scaffold an agent, add a real tool, test it offline, then run it and evaluate it against the model.

    [:octicons-arrow-right-24: Your first agent](first-agent.md)

</div>

## What you need

- Python 3.10 or later
- Access to Claude through one of the [supported providers](../guides/configuration.md#providers): the Anthropic API, Amazon Bedrock, Google Vertex AI or Microsoft Foundry
- About ten minutes

## Core ideas

An agent is made of two parts:

| Part | Answers | Type |
|---|---|---|
| **Spec** | *What is this agent?* Its instructions, tools, output shape, memory and hooks. | [`AgentSpec`](../reference/api/agent.md) |
| **Config** | *Where does it run?* Provider, model, effort, turn and budget caps. | [`AgentConfig`](../reference/api/config.md) |

The spec ships with the code. The config comes from the environment. The same agent runs on a laptop against the Anthropic API and in production on Bedrock without code changes.

Each run returns an [`AgentResult`](../reference/api/result.md): the final text, structured output, the tool calls with their results, cost, token usage and the session ID.
