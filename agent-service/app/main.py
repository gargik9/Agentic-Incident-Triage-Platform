import logging
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, HTTPException

from .alert_client import AlertServiceClient
from .config import Settings, get_settings
from .consumer import SqsConsumer
from .graph import Investigator
from .llm import build_claude_client, new_model
from .slack import SlackNotifier
from .tools import ToolBox
from .tools.local import LocalDataSource

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("agent-service")


def build_investigator(settings: Settings) -> Investigator:
    if settings.data_source == "aws":
        from .tools.aws import AwsDataSource

        source = AwsDataSource(settings.aws_region, settings.ecs_cluster, settings.log_group_prefix)
    else:
        source = LocalDataSource(settings.fixtures_dir)

    # One SDK client for the process; a fresh model wrapper per investigation.
    claude = None if settings.llm_provider == "fake" else build_claude_client(settings)
    return Investigator(
        model_factory=lambda: new_model(settings, claude),
        toolbox=ToolBox(source),
        alerts=AlertServiceClient(settings.alert_service_url),
        slack=SlackNotifier(settings.slack_webhook_url, settings.dashboard_url),
        max_steps=settings.max_agent_steps,
    )


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    app.state.investigator = build_investigator(settings)
    consumer = None
    if settings.sqs_queue_url:
        consumer = SqsConsumer(settings.sqs_queue_url, app.state.investigator,
                               settings.aws_region, settings.sqs_endpoint)
        consumer.start()
    else:
        log.info("SQS_QUEUE_URL not set; only POST /investigations/{id} will trigger investigations")
    log.info("agent-service ready (llm=%s, data=%s)", settings.llm_provider, settings.data_source)
    yield
    if consumer:
        consumer.stop()


app = FastAPI(title="agent-service", lifespan=lifespan)


@app.get("/health")
def health() -> dict:
    return {"status": "UP"}


@app.post("/investigations/{incident_id}")
def investigate(incident_id: str) -> dict:
    """Run an investigation now, outside the queue. Handy for demos and debugging."""
    try:
        findings = app.state.investigator.investigate(incident_id)
    except httpx.HTTPStatusError as e:
        if e.response.status_code == 404:
            raise HTTPException(404, f"incident {incident_id} not found") from e
        raise
    if findings is None:
        raise HTTPException(409, f"incident {incident_id} is already triaged")
    return {"incidentId": incident_id, "findings": findings}
