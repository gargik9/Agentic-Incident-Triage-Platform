from functools import lru_cache
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """All configuration comes from environment variables (or a local .env file)."""

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # Where incidents live.
    alert_service_url: str = "http://localhost:8080"

    # SQS. Leave queue_url empty to run without a consumer (manual /investigations only).
    sqs_queue_url: str = ""
    sqs_endpoint: str = ""  # ElasticMQ locally, empty on AWS
    aws_region: str = "us-east-2"

    # Which model answers. "fake" is a scripted stand-in so the pipeline runs with no
    # credentials; "anthropic" uses the Claude API; "bedrock" uses Amazon Bedrock.
    llm_provider: Literal["fake", "anthropic", "bedrock"] = "fake"
    # Bedrock: prefixed with "us.anthropic." automatically (cross-region inference
    # profile; Claude models on Bedrock have no on-demand throughput, and this
    # account doesn't have bedrock-mantle access). Pinned to Sonnet 4.6: it's the
    # only model this account has access to that also supports the effort
    # parameter below (Haiku 4.5 is accessible but rejects it outright).
    claude_model: str = "claude-sonnet-4-6"
    # Same model as above: no other accessible model on this account supports
    # effort, so the refusal-fallback is a no-op until more model access is granted.
    claude_fallback_model: str = "claude-sonnet-4-6"  # used if the main model declines
    claude_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    max_agent_steps: int = 8  # hard cap on model turns per investigation

    # Where the agent's tools read from: bundled sample data, or real CloudWatch/ECS.
    data_source: Literal["local", "aws"] = "local"
    fixtures_dir: str = "fixtures"
    ecs_cluster: str = "incident-triage"
    log_group_prefix: str = "/ecs/"

    # Slack incoming webhook. Empty = print the message to the log instead.
    slack_webhook_url: str = ""
    dashboard_url: str = "http://localhost:5173"


@lru_cache
def get_settings() -> Settings:
    return Settings()
