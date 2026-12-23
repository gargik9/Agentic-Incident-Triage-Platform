"""Long-polls SQS for incident.opened events and runs an investigation for each.

Delivery semantics:
- A message is deleted only after its investigation finishes, so a crash or a
  failed run leaves it on the queue. It reappears after the visibility timeout
  and is retried; after 3 failed receives SQS moves it to the dead-letter queue.
- SQS may deliver a message more than once. Investigator skips incidents that
  are already TRIAGED, which makes reprocessing harmless.
"""

import json
import logging
import threading

import boto3

from .graph import Investigator

log = logging.getLogger(__name__)

# Longer than the slowest investigation we expect, so a message is not handed
# to a second worker while the first one is still on it.
VISIBILITY_TIMEOUT_SECONDS = 300


class SqsConsumer:
    def __init__(self, queue_url: str, investigator: Investigator, region: str, endpoint: str = ""):
        self.queue_url = queue_url
        self.investigator = investigator
        self.sqs = boto3.client("sqs", region_name=region, endpoint_url=endpoint or None)
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, name="sqs-consumer", daemon=True)

    def start(self) -> None:
        log.info("Consuming %s", self.queue_url)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._thread.join(timeout=25)  # at most one long poll

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                response = self.sqs.receive_message(
                    QueueUrl=self.queue_url,
                    MaxNumberOfMessages=1,
                    WaitTimeSeconds=20,
                    VisibilityTimeout=VISIBILITY_TIMEOUT_SECONDS,
                    MessageAttributeNames=["All"],
                    AttributeNames=["ApproximateReceiveCount"],
                )
            except Exception:
                log.exception("receive_message failed; retrying in 5s")
                self._stop.wait(5)
                continue
            for message in response.get("Messages", []):
                self.handle(message)

    def handle(self, message: dict) -> None:
        try:
            event = json.loads(message["Body"])
        except json.JSONDecodeError:
            log.error("Dropping message %s: body is not JSON", message["MessageId"])
            self._delete(message)
            return
        if event.get("type") != "incident.opened" or "incidentId" not in event:
            log.warning("Dropping message %s: unexpected event %r", message["MessageId"], event.get("type"))
            self._delete(message)
            return

        incident_id = str(event["incidentId"])
        try:
            self.investigator.investigate(incident_id)
        except Exception:
            # Leave it on the queue: SQS retries it, then dead-letters it.
            log.exception("Investigation of incident %s failed (receive count %s)", incident_id,
                          message.get("Attributes", {}).get("ApproximateReceiveCount", "?"))
            return
        self._delete(message)

    def _delete(self, message: dict) -> None:
        self.sqs.delete_message(QueueUrl=self.queue_url, ReceiptHandle=message["ReceiptHandle"])
