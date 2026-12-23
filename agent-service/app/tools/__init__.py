"""The agent's tools: what it can look at while investigating.

Each tool has a JSON schema (sent to Claude) and a Python implementation that
calls a DataSource. Swapping the DataSource switches between the bundled sample
data and real AWS without the agent noticing.
"""

import json
import logging
from typing import Any, Protocol

log = logging.getLogger(__name__)

METRICS = ["error_rate", "latency_p99", "request_count", "cpu", "db_connections"]

# Tool results are truncated to keep each turn small (and cheap).
MAX_RESULT_CHARS = 6000


class DataSource(Protocol):
    def query_logs(self, service: str, contains: str, minutes: int) -> list[dict]: ...
    def get_metric(self, service: str, metric: str, minutes: int) -> dict: ...
    def list_deploys(self, service: str, hours: int) -> list[dict]: ...


TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "query_logs",
        "description": (
            "Search a service's application logs, newest first (at most 50 lines). "
            "Use `contains` to filter by a substring such as 'ERROR', 'timeout' or an "
            "exception name; pass an empty string to get all recent lines."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "service": {"type": "string", "description": "Service name, e.g. 'orders'."},
                "contains": {"type": "string", "description": "Substring to match; '' for no filter."},
                "minutes": {"type": "integer", "description": "How far back to look, 1-1440."},
            },
            "required": ["service", "contains", "minutes"],
            "additionalProperties": False,
        },
    },
    {
        "name": "get_metric",
        "description": (
            "Get a time series for one service metric at 1-minute resolution, with a "
            "summary (baseline, peak, latest). error_rate is a percent of requests, "
            "latency_p99 is milliseconds, db_connections is active pool connections."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "service": {"type": "string"},
                "metric": {"type": "string", "enum": METRICS},
                "minutes": {"type": "integer", "description": "How far back to look, 5-1440."},
            },
            "required": ["service", "metric", "minutes"],
            "additionalProperties": False,
        },
    },
    {
        "name": "list_recent_deploys",
        "description": (
            "List deployments of a service, newest first, with version, time and "
            "change description. Use it to check whether a change lines up with when "
            "the problem started."
        ),
        "strict": True,
        "input_schema": {
            "type": "object",
            "properties": {
                "service": {"type": "string"},
                "hours": {"type": "integer", "description": "How far back to look, 1-168."},
            },
            "required": ["service", "hours"],
            "additionalProperties": False,
        },
    },
]


def _clamp(value: int, low: int, high: int) -> int:
    return max(low, min(high, int(value)))


def summarize_series(points: list[dict]) -> dict:
    """Baseline = median of the oldest half; the agent reasons better from this than raw points."""
    values = [p["value"] for p in points]
    if not values:
        return {"points": 0}
    older = sorted(values[: max(1, len(values) // 2)])
    peak = max(points, key=lambda p: p["value"])
    return {
        "points": len(values),
        "baseline": older[len(older) // 2],
        "peak": peak["value"],
        "peak_at": peak["timestamp"],
        "latest": values[-1],
    }


class ToolBox:
    def __init__(self, source: DataSource):
        self.source = source
        self.specs = TOOL_SPECS

    def run(self, name: str, args: dict) -> tuple[str, bool]:
        """Run one tool call. Returns (result text, is_error); errors go back to the model."""
        try:
            if name == "query_logs":
                result: Any = self.source.query_logs(
                    args["service"], args.get("contains", ""), _clamp(args["minutes"], 1, 1440))
            elif name == "get_metric":
                if args["metric"] not in METRICS:
                    return f"Unknown metric {args['metric']!r}; choose one of {METRICS}.", True
                series = self.source.get_metric(
                    args["service"], args["metric"], _clamp(args["minutes"], 5, 1440))
                result = {**series, "summary": summarize_series(series.get("datapoints", []))}
            elif name == "list_recent_deploys":
                result = self.source.list_deploys(args["service"], _clamp(args["hours"], 1, 168))
            else:
                return f"Unknown tool {name!r}.", True
        except KeyError as e:
            return f"Missing argument: {e}", True
        except Exception as e:  # a data source failure should not kill the investigation
            log.exception("Tool %s failed", name)
            return f"{name} failed: {type(e).__name__}: {e}", True

        text = json.dumps(result, default=str)
        if len(text) > MAX_RESULT_CHARS:
            text = text[:MAX_RESULT_CHARS] + " ...[truncated]"
        return text, False
