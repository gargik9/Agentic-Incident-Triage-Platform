import logging

import httpx

log = logging.getLogger(__name__)

SEVERITY_EMOJI = {"LOW": ":large_blue_circle:", "MEDIUM": ":large_yellow_circle:",
                  "HIGH": ":large_orange_circle:", "CRITICAL": ":red_circle:"}


def format_findings(findings: dict) -> str:
    """Plain-text version stored on the incident (rootCauseSummary, max 8000 chars)."""
    lines = [
        findings["summary"],
        "",
        f"Root cause: {findings['root_cause']}",
        f"Confidence: {findings['confidence']}",
        f"Suspected deploy: {findings['suspected_deploy']}",
        "",
        "Evidence:",
        *[f"- {e}" for e in findings["evidence"]],
        "",
        "Recommended actions:",
        *[f"- {a}" for a in findings["recommended_actions"]],
    ]
    return "\n".join(lines)[:8000]


def slack_message(incident: dict, findings: dict, dashboard_url: str) -> dict:
    emoji = SEVERITY_EMOJI.get(incident["severity"], ":warning:")
    bullets = lambda items: "\n".join(f"• {i}" for i in items) or "—"  # noqa: E731
    return {
        "text": f"{incident['alarmName']}: {findings['summary']}",  # notification fallback
        "blocks": [
            {"type": "header", "text": {"type": "plain_text",
                                        "text": f"{incident['severity']} · {incident['alarmName']}"[:150]}},
            {"type": "section", "text": {"type": "mrkdwn", "text": f"{emoji} *{findings['summary']}*"}},
            {"type": "section", "fields": [
                {"type": "mrkdwn", "text": f"*Service*\n{incident['service']}"},
                {"type": "mrkdwn", "text": f"*Confidence*\n{findings['confidence']}"},
                {"type": "mrkdwn", "text": f"*Suspected deploy*\n{findings['suspected_deploy']}"},
            ]},
            {"type": "section", "text": {"type": "mrkdwn",
                                         "text": f"*Root cause*\n{findings['root_cause']}"[:3000]}},
            {"type": "section", "text": {"type": "mrkdwn",
                                         "text": f"*Evidence*\n{bullets(findings['evidence'])}"[:3000]}},
            {"type": "section", "text": {"type": "mrkdwn",
                                         "text": f"*Next steps*\n{bullets(findings['recommended_actions'])}"[:3000]}},
            {"type": "context", "elements": [{"type": "mrkdwn",
                                              "text": f"<{dashboard_url}/incidents/{incident['id']}|Open in dashboard>"
                                                      " · triaged by the incident agent"}]},
        ],
    }


class SlackNotifier:
    def __init__(self, webhook_url: str, dashboard_url: str, http: httpx.Client | None = None):
        self.webhook_url = webhook_url
        self.dashboard_url = dashboard_url
        self.http = http or httpx.Client(timeout=10.0)

    def post(self, incident: dict, findings: dict) -> None:
        message = slack_message(incident, findings, self.dashboard_url)
        if not self.webhook_url:
            log.info("SLACK_WEBHOOK_URL not set; would have posted:\n%s", format_findings(findings))
            return
        try:
            self.http.post(self.webhook_url, json=message).raise_for_status()
        except httpx.HTTPError:
            # The finding is already saved on the incident; a Slack outage should not
            # make SQS redeliver and re-run the whole investigation.
            log.exception("Slack post failed for incident %s", incident["id"])
