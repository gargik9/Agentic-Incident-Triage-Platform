"""The model behind the agent.

ClaudeModel talks to Claude through the official Anthropic SDK, either on Amazon
Bedrock (AnthropicBedrockMantle) or on the Claude API. FakeModel follows a fixed
script so the whole pipeline runs locally and in tests without credentials.

Messages use the Claude Messages API format throughout; the LangGraph state
stores them as-is.
"""

import json
import logging
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any, Protocol

from .config import Settings
from .prompts import FINDINGS_REQUEST, FINDINGS_SCHEMA

log = logging.getLogger(__name__)


@dataclass
class ToolCall:
    id: str
    name: str
    input: dict


@dataclass
class ModelTurn:
    content: list[Any]  # assistant content blocks, appended to history unchanged
    tool_calls: list[ToolCall] = field(default_factory=list)
    text: str = ""


class ModelError(RuntimeError):
    """The model could not produce a usable answer (refusal, truncation, bad JSON)."""


class ChatModel(Protocol):
    def next_turn(self, system: str, messages: list, tools: list[dict]) -> ModelTurn: ...
    def findings(self, system: str, messages: list, tools: list[dict]) -> dict: ...


# --------------------------------------------------------------------------- Claude


class ClaudeModel:
    """One instance per investigation: the fallback state pins a conversation to
    whichever model accepted it, so it must not be shared between incidents."""

    def __init__(self, client: Any, model: str, effort: str):
        from anthropic import BetaFallbackState

        self.client = client
        self.model = model
        self.effort = effort
        self.fallback_state = BetaFallbackState()

    def _create(self, system: str, messages: list, tools: list[dict], output_config: dict):
        with self.fallback_state:
            response = self.client.beta.messages.create(
                model=self.model,
                max_tokens=16000,
                # The system prompt and tools never change between turns, so the
                # cache serves them (and the growing history) at a fraction of the cost.
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                tools=tools,
                messages=messages,
                output_config=output_config,
            )
        log.info("model=%s stop=%s in=%s cached=%s out=%s", response.model, response.stop_reason,
                 response.usage.input_tokens, response.usage.cache_read_input_tokens,
                 response.usage.output_tokens)
        if response.stop_reason == "refusal":
            category = response.stop_details.category if response.stop_details else None
            raise ModelError(f"model declined the request (category={category})")
        if response.stop_reason == "max_tokens":
            raise ModelError("model response hit max_tokens")
        return response

    def next_turn(self, system: str, messages: list, tools: list[dict]) -> ModelTurn:
        response = self._create(system, messages, tools, {"effort": self.effort})
        return ModelTurn(
            content=response.content,
            tool_calls=[ToolCall(b.id, b.name, b.input) for b in response.content if b.type == "tool_use"],
            text="".join(b.text for b in response.content if b.type == "text"),
        )

    def findings(self, system: str, messages: list, tools: list[dict]) -> dict:
        # Same tools as the loop, so the cached prefix still matches; the JSON
        # schema makes the reply machine-readable.
        request = messages + [{"role": "user", "content": FINDINGS_REQUEST}]
        response = self._create(system, request, tools, {
            "effort": self.effort,
            "format": {"type": "json_schema", "schema": FINDINGS_SCHEMA},
        })
        text = "".join(b.text for b in response.content if b.type == "text")
        try:
            return json.loads(text)
        except json.JSONDecodeError as e:
            raise ModelError(f"findings were not valid JSON: {e}") from e


def build_claude_client(settings: Settings) -> tuple[Any, str]:
    """Returns (client, model id). If the main model declines a request, the SDK's
    middleware retries it on the fallback model."""
    from anthropic import BetaRefusalFallbackMiddleware

    if settings.llm_provider == "bedrock":
        from anthropic import AnthropicBedrock

        fallback = [{"model": f"us.anthropic.{settings.claude_fallback_model}"}]
        client = AnthropicBedrock(
            aws_region=settings.aws_region,
            middleware=[BetaRefusalFallbackMiddleware(fallback)],
        )
        return client, f"us.anthropic.{settings.claude_model}"

    from anthropic import Anthropic

    fallback = [{"model": settings.claude_fallback_model}]
    client = Anthropic(middleware=[BetaRefusalFallbackMiddleware(fallback)])
    return client, settings.claude_model


# ----------------------------------------------------------------------------- Fake


class FakeModel:
    """Investigates the way a careful engineer would, but from a fixed script.

    Turn 1 calls all three tools in parallel; turn 2 concludes. The findings are
    worked out from the tool results with simple rules. Good enough to exercise
    the graph, the tools, SQS, the alert-service and Slack end to end.
    """

    def next_turn(self, system: str, messages: list, tools: list[dict]) -> ModelTurn:
        service = _service_from(messages)
        if len(messages) == 1:
            calls = [
                ToolCall("fake_1", "list_recent_deploys", {"service": service, "hours": 24}),
                ToolCall("fake_2", "query_logs", {"service": service, "contains": "ERROR", "minutes": 60}),
                ToolCall("fake_3", "get_metric", {"service": service, "metric": "error_rate", "minutes": 60}),
            ]
            content = [{"type": "text", "text": "Checking deploys, error logs and error rate."}] + [
                {"type": "tool_use", "id": c.id, "name": c.name, "input": c.input} for c in calls]
            return ModelTurn(content=content, tool_calls=calls)
        text = "Investigation complete."
        return ModelTurn(content=[{"type": "text", "text": text}], text=text)

    def findings(self, system: str, messages: list, tools: list[dict]) -> dict:
        results = _tool_results(messages)
        deploys = results.get("list_recent_deploys") or []
        logs = results.get("query_logs") or []
        metric = results.get("get_metric") or {}
        summary = metric.get("summary", {})

        top_error, count = Counter(_normalize(line["message"]) for line in logs).most_common(1)[0] \
            if logs else ("no error logs", 0)
        evidence = []
        if summary.get("points"):
            evidence.append(f"error_rate rose from a baseline of {summary['baseline']}% to "
                            f"{summary['peak']}% (peak at {summary['peak_at']}).")
        if logs:
            evidence.append(f"{count} of {len(logs)} recent ERROR lines match: {top_error}")

        deploy = deploys[0] if deploys else None
        if deploy:
            evidence.append(f"{deploy['version']} was deployed at {deploy['deployedAt']}: "
                            f"{deploy['description']}")
            return {
                "summary": f"Errors started right after {deploy['version']} was deployed.",
                "root_cause": f"Likely regression in {deploy['version']} ({deploy['description']}); "
                              f"errors are dominated by: {top_error}",
                "confidence": "medium",
                "evidence": evidence,
                "suspected_deploy": deploy["version"],
                "recommended_actions": [f"Roll back to the previous version of {_service_from(messages)}.",
                                        "Confirm the error rate recovers after rollback."],
            }
        return {
            "summary": "Errors rose with no deploy in the last 24 hours.",
            "root_cause": f"Not caused by a deploy; errors are dominated by: {top_error}",
            "confidence": "low",
            "evidence": evidence + ["No deploys in the last 24 hours."],
            "suspected_deploy": "none",
            "recommended_actions": ["Check the health of downstream dependencies named in the errors."],
        }


def _service_from(messages: list) -> str:
    first = messages[0]["content"]
    match = re.search(r"^Service: (.+)$", first, re.MULTILINE)
    return match.group(1).strip() if match else "unknown"


def _tool_results(messages: list) -> dict[str, Any]:
    """Map tool name -> parsed result, by pairing tool_use ids with tool_result blocks."""
    names: dict[str, str] = {}
    out: dict[str, Any] = {}
    for message in messages:
        if not isinstance(message["content"], list):
            continue
        for block in message["content"]:
            block = block if isinstance(block, dict) else block.model_dump()
            if block["type"] == "tool_use":
                names[block["id"]] = block["name"]
            elif block["type"] == "tool_result" and not block.get("is_error"):
                try:
                    out[names[block["tool_use_id"]]] = json.loads(block["content"])
                except (KeyError, json.JSONDecodeError):
                    pass
    return out


def _normalize(message: str) -> str:
    """Group log lines that differ only in ids and counts."""
    message = re.sub(r"^(GET|POST|PUT|PATCH|DELETE) \S+ \d{3} - ", "", message)
    return re.sub(r"\d+", "N", message)


# -------------------------------------------------------------------------- factory


def new_model(settings: Settings, client_and_model: tuple[Any, str] | None) -> ChatModel:
    if settings.llm_provider == "fake":
        return FakeModel()
    client, model = client_and_model
    return ClaudeModel(client, model, settings.claude_effort)
