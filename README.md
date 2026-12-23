# Agentic Incident Triage Platform

Microservices that triage production alerts: an alarm opens an incident, an agent
investigates logs, metrics and recent deploys, and a root-cause summary is posted
before a human looks.

```
CloudWatch alarm ──POST /api/alerts──> alert-service (Spring Boot) ──> PostgreSQL
                                             │  after commit
                                             v
                                   SQS: incident-events (+ DLQ)
                                             │  long poll
                                             v
                                agent-service (FastAPI + LangGraph)
                                  │  Claude on Amazon Bedrock
                                  │  tools: query_logs · get_metric · list_recent_deploys
                                  ├──PATCH /api/incidents/{id}──> alert-service (TRIAGED + root cause)
                                  └──> Slack webhook
```

## Services

| Service | Stack | Status |
|---|---|---|
| `alert-service` | Spring Boot, PostgreSQL, SQS producer | built |
| `agent-service` | FastAPI, LangGraph, Claude (Amazon Bedrock), SQS consumer | built |
| `dashboard` | React + Vite (dev server) | built |
| `demo-app` (failure target) | TBD | planned |
| AWS deploy | ECS Fargate, RDS, SQS, CloudWatch | planned |

## Run locally

Requires Docker. No AWS account or API key needed.

```bash
docker compose up --build
```

| URL | What |
|---|---|
| http://localhost:8080 | alert-service |
| http://localhost:8000/docs | agent-service API |
| http://localhost:5173 | dashboard |
| http://localhost:9324 | ElasticMQ (local SQS); `python scripts/queues.py` shows queue counts |

```bash
# fire an alarm; within a second or two the agent has triaged it
curl -X POST localhost:8080/api/alerts -H 'Content-Type: application/json' \
  -d '{"alarmName":"orders-5xx-high","service":"orders","severity":"HIGH","description":"5xx rate above 5%"}'

curl localhost:8080/api/incidents          # status TRIAGED, rootCauseSummary filled in
docker compose logs agent-service          # the investigation, step by step
```

Two sample scenarios ship in `agent-service/fixtures/`:
- `orders`: a deploy shrank the DB connection pool (the deploy is to blame)
- `payments`: a downstream fraud-check API got slow (no deploy is to blame)

### Using real Claude

By default the agent uses `LLM_PROVIDER=fake`, a scripted model, so the pipeline runs for free.
To have Claude do the investigation:

```bash
# Claude API
LLM_PROVIDER=anthropic ANTHROPIC_API_KEY=sk-ant-... docker compose up --build

# Amazon Bedrock (needs AWS credentials with bedrock:InvokeModel)
LLM_PROVIDER=bedrock docker compose up --build
```

To post to Slack, create an [incoming webhook](https://api.slack.com/messaging/webhooks)
and set `SLACK_WEBHOOK_URL`. Without it, the message is written to the agent's log.

## alert-service API

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/alerts` | Alarm webhook; opens an incident and publishes `incident.opened` |
| GET | `/api/incidents` | List incidents, newest first; optional `status` filter |
| GET | `/api/incidents/{id}` | Get one incident |
| PATCH | `/api/incidents/{id}` | Update `status` and/or `rootCauseSummary` |
| GET | `/actuator/health` | Health check |

Severity: `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`.
Status: `OPEN`, `INVESTIGATING`, `TRIAGED`, `RESOLVED`.

## agent-service

| Method | Path | Purpose |
|---|---|---|
| POST | `/investigations/{incidentId}` | Investigate now, outside the queue (demo/debug) |
| GET | `/health` | Health check |

The investigation is a LangGraph state machine (`agent-service/app/graph.py`):

```
start → agent ⇄ tools → summarize → report
```

- **agent**: one Claude turn; Claude calls tools (often several in parallel) or concludes
- **tools**: runs the requested calls and returns all the results in one message; tool errors go back to Claude instead of crashing the run
- **summarize**: asks for findings matching a JSON schema (summary, root cause, confidence, evidence, suspected deploy, actions)
- **report**: PATCHes the incident to `TRIAGED` and posts to Slack

Reliability choices:
- **Publish after commit.** alert-service sends the SQS event in an `AFTER_COMMIT` listener, so the agent never sees an incident that was rolled back.
- **At-least-once, idempotent.** The SQS message is deleted only after the investigation finishes. Failures are retried, and after 3 failed attempts the message goes to `incident-events-dlq`. Incidents that are already `TRIAGED` are skipped, so a redelivered message is harmless.
- **Bounded agent.** `MAX_AGENT_STEPS` (default 8) caps the number of model turns.
- **Model setup.** Claude Sonnet 4.6 at `medium` effort, with prompt caching on the system prompt and tools. The refusal-fallback middleware is wired up but currently a no-op (see `CLAUDE_MODEL` below).

Main settings (environment variables, see `agent-service/app/config.py`):

| Variable | Default | |
|---|---|---|
| `LLM_PROVIDER` | `fake` | `fake`, `anthropic` or `bedrock` |
| `CLAUDE_MODEL` | `claude-sonnet-4-6` | `us.anthropic.` is added on Bedrock (cross-region inference profile) |
| `CLAUDE_EFFORT` | `medium` | `low` … `max`; lower is cheaper and faster |
| `DATA_SOURCE` | `local` | `local` (fixtures) or `aws` (CloudWatch Logs Insights, CloudWatch metrics, ECS deployments) |
| `SQS_QUEUE_URL` | empty | empty = no consumer |
| `SLACK_WEBHOOK_URL` | empty | empty = log only |

## dashboard

| Route | Purpose |
|---|---|
| `/` | Incident list, newest first; filter by status, click a row for detail |
| `/incidents/{id}` | Incident detail: full fields, root-cause summary, status actions |

Polls alert-service directly from the browser every 4 seconds on both views, so an
incident's status flips from `OPEN` to `TRIAGED` without a manual refresh once the
agent finishes. This is also the exact path the Slack "Open in dashboard" link points
at (`agent-service/app/slack.py`), so `DASHBOARD_URL` on agent-service and this
service's own origin must agree — both default to `http://localhost:5173`.

| Variable | Default | |
|---|---|---|
| `VITE_ALERT_SERVICE_URL` | `http://localhost:8080` | Where the browser reaches alert-service (not the Docker-internal hostname) |

Requires CORS on alert-service (`DASHBOARD_ORIGIN`, default `http://localhost:5173`); see `alert-service/src/main/java/com/triage/alert/WebConfig.java`.

## Tests

```bash
# alert-service: JDK 17+ and Maven
cd alert-service && mvn test

# agent-service: Python 3.12+
cd agent-service
python -m venv .venv && .venv/bin/pip install -r requirements.txt pytest   # Windows: .venv\Scripts\
.venv/bin/python -m pytest
```

## Next steps

- `demo-app`: a service that can be made to fail on demand, emitting EMF metrics to `IncidentTriage/App`
- AWS: ECS Fargate services, RDS Postgres, SQS + DLQ, CloudWatch alarm → SNS → alert-service, IAM task roles, Bedrock access
- Transactional outbox in alert-service, so an SQS outage cannot drop an event
