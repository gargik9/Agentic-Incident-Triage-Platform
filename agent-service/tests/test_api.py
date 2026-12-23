import httpx
from fastapi.testclient import TestClient

from app.graph import Investigator
from app.llm import FakeModel
from app.main import app


def test_health_and_manual_investigation(monkeypatch, toolbox, alerts, slack):
    monkeypatch.delenv("SQS_QUEUE_URL", raising=False)
    incident_id = alerts.open("orders")

    with TestClient(app) as client:  # runs the lifespan (no SQS consumer without a queue URL)
        app.state.investigator = Investigator(FakeModel, toolbox, alerts, slack, max_steps=8)

        assert client.get("/health").json() == {"status": "UP"}

        first = client.post(f"/investigations/{incident_id}")
        assert first.status_code == 200
        assert first.json()["findings"]["suspected_deploy"] == "orders:v2.3.1"

        again = client.post(f"/investigations/{incident_id}")
        assert again.status_code == 409


def test_unknown_incident_is_404(toolbox, slack):
    class MissingAlerts:
        def get_incident(self, incident_id):
            request = httpx.Request("GET", f"http://alert/api/incidents/{incident_id}")
            raise httpx.HTTPStatusError("not found", request=request,
                                        response=httpx.Response(404, request=request))

    with TestClient(app) as client:
        app.state.investigator = Investigator(FakeModel, toolbox, MissingAlerts(), slack, max_steps=8)
        assert client.post("/investigations/nope").status_code == 404
