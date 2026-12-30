from agent_kit import AgentConfig, Provider


def test_defaults():
    c = AgentConfig()
    assert c.provider is Provider.ANTHROPIC
    assert c.resolved_model() == "claude-opus-5-6"
    assert c.effort == "medium"
    assert c.provider_env() == {}


def test_bedrock_env_and_model_prefix():
    c = AgentConfig(provider="bedrock", aws_region="us-west-2", aws_profile="lc-bedrock-llm-eng")
    assert c.resolved_model() == "global.anthropic.claude-opus-5-6"
    assert c.resolved_model("us.anthropic.claude-opus-5-6") == "us.anthropic.claude-opus-5-6"
    env = c.provider_env()
    assert env["CLAUDE_CODE_USE_BEDROCK"] == "1"
    assert env["AWS_REGION"] == "us-west-2"
    assert env["AWS_PROFILE"] == "lc-bedrock-llm-eng"


def test_vertex_env():
    env = AgentConfig(provider="vertex", gcp_project_id="proj").provider_env()
    assert env == {"CLAUDE_CODE_USE_VERTEX": "1", "ANTHROPIC_VERTEX_PROJECT_ID": "proj", "CLOUD_ML_REGION": "global"}


def test_from_env_with_overrides(monkeypatch):
    monkeypatch.setenv("AGENT_KIT_PROVIDER", "bedrock")
    monkeypatch.setenv("AGENT_KIT_EFFORT", "high")
    monkeypatch.setenv("AGENT_KIT_MAX_TURNS", "12")
    c = AgentConfig.from_env(max_turns=5)
    assert c.provider is Provider.BEDROCK
    assert c.effort == "high"
    assert c.max_turns == 5


def test_cli_telemetry_flag():
    assert AgentConfig(cli_telemetry=True).provider_env()["CLAUDE_CODE_ENABLE_TELEMETRY"] == "1"
