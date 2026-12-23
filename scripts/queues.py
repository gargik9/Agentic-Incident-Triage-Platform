"""Print message counts for the local SQS queues.

    agent-service/.venv/Scripts/python.exe scripts/queues.py    (Windows)
    agent-service/.venv/bin/python scripts/queues.py            (macOS/Linux)
"""

import os

import boto3

endpoint = os.environ.get("SQS_ENDPOINT", "http://localhost:9324")
sqs = boto3.client("sqs", region_name="us-east-1", endpoint_url=endpoint,
                   aws_access_key_id="local", aws_secret_access_key="local")

for name in ["incident-events", "incident-events-dlq"]:
    url = sqs.get_queue_url(QueueName=name)["QueueUrl"]
    attrs = sqs.get_queue_attributes(QueueUrl=url, AttributeNames=["All"])["Attributes"]
    print(f"{name:22} waiting={attrs['ApproximateNumberOfMessages']:>3}  "
          f"in-progress={attrs['ApproximateNumberOfMessagesNotVisible']:>3}")
