"""Runtime configuration: which provider, which model, how much effort.

Every agent built on the kit takes an ``AgentConfig``. It is loaded from
environment variables (prefix ``AGENT_KIT_``) so the same agent code runs
against the Anthropic API, Amazon Bedrock, Google Vertex AI or Microsoft
Foundry without changes.

The Claude Agent SDK runs the Claude Code CLI under the hood, and the CLI picks
its provider from environment variables (``CLAUDE_CODE_USE_BEDROCK`` and so
on). ``AgentConfig.provider_env()`` produces exactly those variables; they are
passed through ``ClaudeAgentOptions.env`` and never written to disk.

No secret values live here. Credentials come from the provider's normal chain
(``ant auth login`` / ``ANTHROPIC_API_KEY``, an AWS profile, GCP ADC).
"""

from __future__ import annotations

import os
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field

EffortLevel = Literal["low", "medium", "high", "xhigh", "max"]

DEFAULT_MODEL = "claude-opus-5-6"

# Model IDs differ per platform. Bedrock serves Opus 5.6 on bedrock-runtime
# under a cross-region inference prefix; Vertex uses the bare first-party ID.
_PROVIDER_MODEL_PREFIX = {
    "anthropic": "",
    "bedrock": "global.anthropic.",
    "vertex": "",
    "foundry": "",
}


class Provider(str, Enum):
    """Where Claude runs. Each value selects the harness's provider variables."""

    ANTHROPIC = "anthropic"
    BEDROCK = "bedrock"
    VERTEX = "vertex"
    FOUNDRY = "foundry"


class AgentConfig(BaseModel):
    """Settings shared by every agent. Override per agent or per environment."""

    provider: Provider = Provider.ANTHROPIC
    model: str = DEFAULT_MODEL
    fallback_model: str | None = None
    effort: EffortLevel = "medium"
    max_turns: int | None = 30
    max_budget_usd: float | None = None

    # Bedrock
    aws_region: str | None = None
    aws_profile: str | None = None
    # Vertex
    gcp_project_id: str | None = None
    gcp_region: str | None = "global"

    # Observability: also turn on the CLI's own OpenTelemetry export.
    cli_telemetry: bool = False

    extra_env: dict[str, str] = Field(default_factory=dict)

    @classmethod
    def from_env(cls, prefix: str = "AGENT_KIT_", **overrides) -> "AgentConfig":
        """Build a config from ``AGENT_KIT_*`` variables, then apply overrides."""
        values: dict = {}
        for name in cls.model_fields:
            if name == "extra_env":
                continue
            raw = os.environ.get(f"{prefix}{name.upper()}")
            if raw is not None:
                values[name] = raw
        values.update({k: v for k, v in overrides.items() if v is not None})
        return cls.model_validate(values)

    def resolved_model(self, model: str | None = None) -> str:
        """Return the platform-specific ID for ``model`` (default: ``self.model``).

        IDs that already carry a platform prefix (``us.anthropic.``) pass through.
        """
        model = model or self.model
        if "." in model.split("claude")[0]:
            return model
        return _PROVIDER_MODEL_PREFIX[self.provider.value] + model

    def provider_env(self) -> dict[str, str]:
        """Environment variables that point the Claude Code CLI at the provider."""
        env: dict[str, str] = {}
        if self.provider is Provider.BEDROCK:
            env["CLAUDE_CODE_USE_BEDROCK"] = "1"
            if self.aws_region:
                env["AWS_REGION"] = self.aws_region
            if self.aws_profile:
                env["AWS_PROFILE"] = self.aws_profile
        elif self.provider is Provider.VERTEX:
            env["CLAUDE_CODE_USE_VERTEX"] = "1"
            if self.gcp_project_id:
                env["ANTHROPIC_VERTEX_PROJECT_ID"] = self.gcp_project_id
            if self.gcp_region:
                env["CLOUD_ML_REGION"] = self.gcp_region
        elif self.provider is Provider.FOUNDRY:
            env["CLAUDE_CODE_USE_FOUNDRY"] = "1"

        if self.cli_telemetry:
            env["CLAUDE_CODE_ENABLE_TELEMETRY"] = "1"
            # Exporter choice and endpoint follow the standard OTEL_* variables,
            # which are inherited from the parent process if set.

        env.update(self.extra_env)
        return env
