import json

from app.consumer import SqsConsumer


class StubSqs:
    def __init__(self):
        self.deleted = []

    def delete_message(self, QueueUrl, ReceiptHandle):
        self.deleted.append(ReceiptHandle)


class StubInvestigator:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []

    def investigate(self, incident_id):
        self.calls.append(incident_id)
        if self.fail:
            raise RuntimeError("model unavailable")


def consumer_with(investigator):
    consumer = SqsConsumer("http://q", investigator, region="us-east-1", endpoint="http://localhost:9324")
    consumer.sqs = StubSqs()
    return consumer


def message(body, handle="h1"):
    return {"MessageId": "m1", "ReceiptHandle": handle, "Body": body}


def test_successful_investigation_deletes_the_message():
    investigator = StubInvestigator()
    consumer = consumer_with(investigator)
    consumer.handle(message(json.dumps({"type": "incident.opened", "incidentId": "42"})))
    assert investigator.calls == ["42"]
    assert consumer.sqs.deleted == ["h1"]


def test_failed_investigation_leaves_the_message_for_retry():
    consumer = consumer_with(StubInvestigator(fail=True))
    consumer.handle(message(json.dumps({"type": "incident.opened", "incidentId": "42"})))
    assert consumer.sqs.deleted == []


def test_malformed_and_unknown_messages_are_dropped():
    investigator = StubInvestigator()
    consumer = consumer_with(investigator)
    consumer.handle(message("not json", "h1"))
    consumer.handle(message(json.dumps({"type": "incident.resolved", "incidentId": "1"}), "h2"))
    assert investigator.calls == []
    assert consumer.sqs.deleted == ["h1", "h2"]
