import httpx


class AlertServiceClient:
    """REST client for the Spring Boot alert-service."""

    def __init__(self, base_url: str, http: httpx.Client | None = None):
        self.http = http or httpx.Client(base_url=base_url, timeout=10.0)

    def get_incident(self, incident_id: str) -> dict:
        response = self.http.get(f"/api/incidents/{incident_id}")
        response.raise_for_status()
        return response.json()

    def update_incident(self, incident_id: str, *, status: str | None = None,
                        root_cause_summary: str | None = None) -> dict:
        body = {}
        if status:
            body["status"] = status
        if root_cause_summary is not None:
            body["rootCauseSummary"] = root_cause_summary
        response = self.http.patch(f"/api/incidents/{incident_id}", json=body)
        response.raise_for_status()
        return response.json()
