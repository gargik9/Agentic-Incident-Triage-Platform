import json

from app.graph import Investigator
from app.llm import FakeModel, ModelTurn, ToolCall
from app.slack import format_findings, slack_message


def make_investigator(model_factory, toolbox, alerts, slack, max_steps=8):
    return Investigator(model_factory, toolbox, alerts, slack, max_steps)


def test_bad_deploy_is_blamed_and_incident_is_triaged(toolbox, alerts, slack):
    incident_id = alerts.open("orders")
    findings = make_investigator(FakeModel, toolbox, alerts, slack).investigate(incident_id)

    assert findings["suspected_deploy"] == "orders:v2.3.1"
    assert "HikariPool" in findings["root_cause"]
    statuses = [u["status"] for _, u in alerts.updates if "status" in u]
    assert statuses == ["INVESTIGATING", "TRIAGED"]
    assert "orders:v2.3.1" in alerts.incidents[incident_id]["rootCauseSummary"]
    assert len(slack.posts) == 1


def test_no_deploy_means_no_deploy_is_blamed(toolbox, alerts, slack):
    incident_id = alerts.open("payments")
    findings = make_investigator(FakeModel, toolbox, alerts, slack).investigate(incident_id)

    assert findings["suspected_deploy"] == "none"
    assert "fraud-check" in findings["root_cause"]


def test_already_triaged_incident_is_skipped(toolbox, alerts, slack):
    """SQS can redeliver; a second run must not redo the work or re-post to Slack."""
    incident_id = alerts.open("orders")
    investigator = make_investigator(FakeModel, toolbox, alerts, slack)
    investigator.investigate(incident_id)
    assert investigator.investigate(incident_id) is None
    assert len(slack.posts) == 1


class EndlessModel:
    """Asks for a tool on every turn, to check the step cap."""

    def __init__(self):
        self.turns = 0
        self.findings_history = None

    def next_turn(self, system, messages, tools):
        self.turns += 1
        call = ToolCall(f"t{self.turns}", "get_metric", {"service": "orders", "metric": "cpu", "minutes": 30})
        return ModelTurn(content=[{"type": "tool_use", "id": call.id, "name": call.name, "input": call.input}],
                         tool_calls=[call])

    def findings(self, system, messages, tools):
        self.findings_history = messages
        return {"summary": "s", "root_cause": "r", "confidence": "low", "evidence": [],
                "suspected_deploy": "none", "recommended_actions": []}


def test_step_cap_stops_the_loop_and_every_tool_call_gets_a_result(toolbox, alerts, slack):
    model = EndlessModel()
    make_investigator(lambda: model, toolbox, alerts, slack, max_steps=3).investigate(alerts.open("orders"))

    assert model.turns == 3
    history = model.findings_history
    tool_use_ids = [b["id"] for m in history if m["role"] == "assistant" for b in m["content"]]
    result_ids = [b["tool_use_id"] for m in history if m["role"] == "user" and isinstance(m["content"], list)
                  for b in m["content"]]
    assert tool_use_ids == result_ids  # the API rejects a tool_use without its tool_result


def test_tool_errors_are_returned_to_the_model(toolbox):
    text, is_error = toolbox.run("get_metric", {"service": "orders", "metric": "disk", "minutes": 30})
    assert is_error and "Unknown metric" in text
    text, is_error = toolbox.run("query_logs", {"service": "orders"})
    assert is_error and "Missing argument" in text


def test_metric_summary_shows_baseline_and_peak(toolbox):
    text, is_error = toolbox.run("get_metric", {"service": "orders", "metric": "error_rate", "minutes": 60})
    summary = json.loads(text)["summary"]
    assert not is_error
    assert summary["baseline"] < 1 and summary["peak"] == 13.1


def test_unknown_service_returns_empty_data_not_an_error(toolbox):
    text, is_error = toolbox.run("list_recent_deploys", {"service": "../../etc/passwd", "hours": 24})
    assert not is_error and json.loads(text) == []


def test_slack_message_and_summary_format():
    incident = {"id": "abc", "alarmName": "orders-5xx-high", "service": "orders", "severity": "HIGH"}
    findings = {"summary": "S", "root_cause": "R", "confidence": "high", "evidence": ["e1"],
                "suspected_deploy": "v1", "recommended_actions": ["a1"]}
    message = slack_message(incident, findings, "http://dash")
    assert message["blocks"][0]["text"]["text"] == "HIGH · orders-5xx-high"
    assert "http://dash/incidents/abc" in json.dumps(message)
    assert "- e1" in format_findings(findings)
