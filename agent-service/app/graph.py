"""The investigation, as a LangGraph state machine.

    start ──> agent ──(tool calls?)──> tools ──(steps left?)──> agent
                │ no                     │ no
                v                        v
            summarize <──────────────────┘
                │
                v
              report ──> END

start      marks the incident INVESTIGATING and frames the task
agent      one Claude turn: it either asks for tools or concludes
tools      runs every requested tool call, returns all results in one message
summarize  asks for structured findings (JSON schema)
report     saves the findings on the incident (TRIAGED) and posts to Slack
"""

import logging
import operator
from typing import Annotated, Any, Callable, TypedDict

from langgraph.graph import END, START, StateGraph

from .alert_client import AlertServiceClient
from .llm import ChatModel, ToolCall
from .prompts import SYSTEM_PROMPT, incident_message
from .slack import SlackNotifier, format_findings
from .tools import ToolBox

log = logging.getLogger(__name__)

DONE_STATUSES = {"TRIAGED", "RESOLVED"}


class InvestigationState(TypedDict, total=False):
    incident: dict
    messages: Annotated[list, operator.add]  # nodes return only new messages
    pending: list[ToolCall]
    steps: int
    findings: dict


def build_graph(model: ChatModel, toolbox: ToolBox, alerts: AlertServiceClient,
                slack: SlackNotifier, max_steps: int):

    def start(state: InvestigationState) -> dict:
        incident = state["incident"]
        alerts.update_incident(incident["id"], status="INVESTIGATING")
        return {"messages": [{"role": "user", "content": incident_message(incident)}], "steps": 0}

    def agent(state: InvestigationState) -> dict:
        turn = model.next_turn(SYSTEM_PROMPT, state["messages"], toolbox.specs)
        step = state["steps"] + 1
        log.info("incident %s step %d: %d tool call(s)", state["incident"]["id"], step, len(turn.tool_calls))
        return {"messages": [{"role": "assistant", "content": turn.content}],
                "pending": turn.tool_calls, "steps": step}

    def tools(state: InvestigationState) -> dict:
        results = []
        for call in state["pending"]:
            text, is_error = toolbox.run(call.name, call.input)
            log.info("  %s(%s) -> %d chars%s", call.name, call.input, len(text), " ERROR" if is_error else "")
            results.append({"type": "tool_result", "tool_use_id": call.id, "content": text,
                            "is_error": is_error})
        # All results go back in a single user message, which keeps parallel tool use working.
        return {"messages": [{"role": "user", "content": results}], "pending": []}

    def summarize(state: InvestigationState) -> dict:
        return {"findings": model.findings(SYSTEM_PROMPT, state["messages"], toolbox.specs)}

    def report(state: InvestigationState) -> dict:
        incident, findings = state["incident"], state["findings"]
        alerts.update_incident(incident["id"], status="TRIAGED",
                               root_cause_summary=format_findings(findings))
        slack.post(incident, findings)
        return {}

    def after_agent(state: InvestigationState) -> str:
        # Even on the last step, requested tools must run: every tool_use block
        # needs a matching tool_result before the model can be called again.
        return "tools" if state.get("pending") else "summarize"

    def after_tools(state: InvestigationState) -> str:
        return "agent" if state["steps"] < max_steps else "summarize"

    graph = StateGraph(InvestigationState)
    graph.add_node("start", start)
    graph.add_node("agent", agent)
    graph.add_node("tools", tools)
    graph.add_node("summarize", summarize)
    graph.add_node("report", report)
    graph.add_edge(START, "start")
    graph.add_edge("start", "agent")
    graph.add_conditional_edges("agent", after_agent, ["tools", "summarize"])
    graph.add_conditional_edges("tools", after_tools, ["agent", "summarize"])
    graph.add_edge("summarize", "report")
    graph.add_edge("report", END)
    return graph.compile()


class Investigator:
    """Runs one investigation per incident id. Safe to call twice for the same
    incident (SQS delivers at least once): finished incidents are skipped."""

    def __init__(self, model_factory: Callable[[], ChatModel], toolbox: ToolBox,
                 alerts: AlertServiceClient, slack: SlackNotifier, max_steps: int):
        self.model_factory = model_factory
        self.toolbox = toolbox
        self.alerts = alerts
        self.slack = slack
        self.max_steps = max_steps

    def investigate(self, incident_id: str) -> dict[str, Any] | None:
        incident = self.alerts.get_incident(incident_id)
        if incident["status"] in DONE_STATUSES:
            log.info("incident %s is already %s; skipping", incident_id, incident["status"])
            return None
        graph = build_graph(self.model_factory(), self.toolbox, self.alerts, self.slack, self.max_steps)
        # Each agent+tools pair is 2 graph steps; leave room for start/summarize/report.
        final = graph.invoke({"incident": incident}, {"recursion_limit": 2 * self.max_steps + 10})
        return final["findings"]
