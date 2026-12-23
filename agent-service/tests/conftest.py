import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from app.slack import SlackNotifier  # noqa: E402
from app.tools import ToolBox  # noqa: E402
from app.tools.local import LocalDataSource  # noqa: E402


class FakeAlertService:
    """In-memory stand-in for the Spring Boot alert-service."""

    def __init__(self):
        self.incidents: dict[str, dict] = {}
        self.updates: list[tuple[str, dict]] = []

    def open(self, service: str, alarm: str = "5xx-high", severity: str = "HIGH") -> str:
        incident_id = str(uuid.uuid4())
        self.incidents[incident_id] = {
            "id": incident_id, "alarmName": f"{service}-{alarm}", "service": service,
            "severity": severity, "description": "5xx rate above 5%", "status": "OPEN",
            "rootCauseSummary": None, "createdAt": "2026-12-22T10:00:00Z",
        }
        return incident_id

    def get_incident(self, incident_id: str) -> dict:
        return dict(self.incidents[incident_id])

    def update_incident(self, incident_id, *, status=None, root_cause_summary=None):
        change = {k: v for k, v in {"status": status, "rootCauseSummary": root_cause_summary}.items() if v}
        self.updates.append((incident_id, change))
        self.incidents[incident_id].update(change)
        return self.incidents[incident_id]


class RecordingSlack(SlackNotifier):
    def __init__(self):
        super().__init__(webhook_url="", dashboard_url="http://dash")
        self.posts: list[tuple[dict, dict]] = []

    def post(self, incident, findings):
        self.posts.append((incident, findings))


@pytest.fixture
def alerts():
    return FakeAlertService()


@pytest.fixture
def slack():
    return RecordingSlack()


@pytest.fixture
def toolbox():
    return ToolBox(LocalDataSource(ROOT / "fixtures"))
