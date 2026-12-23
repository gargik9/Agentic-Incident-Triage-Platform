"""Real data from AWS: CloudWatch Logs Insights, CloudWatch metrics and ECS deployments.

Conventions this assumes (the demo app and the deploy step set them up):
- each service logs to the log group f"{log_group_prefix}{service}"
- app metrics are in namespace "IncidentTriage/App" with a "Service" dimension
- each service is an ECS service of the same name in `ecs_cluster`
"""

import time
from datetime import datetime, timedelta, timezone

import boto3

APP_NAMESPACE = "IncidentTriage/App"

# metric -> (namespace, metric name, statistic, unit)
METRIC_MAP = {
    "error_rate": (APP_NAMESPACE, "ErrorRate", "Average", "Percent"),
    "latency_p99": (APP_NAMESPACE, "Latency", "p99", "Milliseconds"),
    "request_count": (APP_NAMESPACE, "RequestCount", "Sum", "Count"),
    "db_connections": (APP_NAMESPACE, "ActiveDbConnections", "Maximum", "Count"),
    "cpu": ("AWS/ECS", "CPUUtilization", "Average", "Percent"),
}


class AwsDataSource:
    def __init__(self, region: str, ecs_cluster: str, log_group_prefix: str):
        self.logs = boto3.client("logs", region_name=region)
        self.cloudwatch = boto3.client("cloudwatch", region_name=region)
        self.ecs = boto3.client("ecs", region_name=region)
        self.cluster = ecs_cluster
        self.log_group_prefix = log_group_prefix

    def query_logs(self, service: str, contains: str, minutes: int) -> list[dict]:
        now = datetime.now(timezone.utc)
        query = "fields @timestamp, @message"
        if contains:
            escaped = contains.replace("\\", "\\\\").replace('"', '\\"')
            query += f' | filter @message like "{escaped}"'
        query += " | sort @timestamp desc | limit 50"
        query_id = self.logs.start_query(
            logGroupName=f"{self.log_group_prefix}{service}",
            startTime=int((now - timedelta(minutes=minutes)).timestamp()),
            endTime=int(now.timestamp()),
            queryString=query,
        )["queryId"]

        deadline = time.monotonic() + 30
        while True:
            result = self.logs.get_query_results(queryId=query_id)
            if result["status"] in ("Complete", "Failed", "Cancelled", "Timeout"):
                break
            if time.monotonic() > deadline:
                self.logs.stop_query(queryId=query_id)
                raise TimeoutError("Logs Insights query took longer than 30s")
            time.sleep(1)
        if result["status"] != "Complete":
            raise RuntimeError(f"Logs Insights query {result['status']}")

        rows = []
        for row in result["results"]:
            fields = {f["field"]: f["value"] for f in row}
            rows.append({"timestamp": fields.get("@timestamp"), "message": fields.get("@message", "")})
        return rows

    def get_metric(self, service: str, metric: str, minutes: int) -> dict:
        namespace, name, stat, unit = METRIC_MAP[metric]
        if namespace == "AWS/ECS":
            dimensions = [{"Name": "ClusterName", "Value": self.cluster},
                          {"Name": "ServiceName", "Value": service}]
        else:
            dimensions = [{"Name": "Service", "Value": service}]
        now = datetime.now(timezone.utc)
        response = self.cloudwatch.get_metric_data(
            MetricDataQueries=[{
                "Id": "m",
                "MetricStat": {
                    "Metric": {"Namespace": namespace, "MetricName": name, "Dimensions": dimensions},
                    "Period": 60,
                    "Stat": stat,
                },
            }],
            StartTime=now - timedelta(minutes=minutes),
            EndTime=now,
            ScanBy="TimestampAscending",
        )
        series = response["MetricDataResults"][0]
        return {
            "metric": metric,
            "unit": unit,
            "datapoints": [
                {"timestamp": t.isoformat(), "value": round(v, 3)}
                for t, v in zip(series["Timestamps"], series["Values"])
            ],
        }

    def list_deploys(self, service: str, hours: int) -> list[dict]:
        services = self.ecs.describe_services(cluster=self.cluster, services=[service])["services"]
        if not services:
            return []
        cutoff = datetime.now(timezone.utc) - timedelta(hours=hours)
        deploys = []
        for d in services[0].get("deployments", []):
            if d["createdAt"] < cutoff:
                continue
            task_def = self.ecs.describe_task_definition(taskDefinition=d["taskDefinition"])["taskDefinition"]
            images = [c["image"] for c in task_def["containerDefinitions"]]
            deploys.append({
                "deployedAt": d["createdAt"].isoformat(),
                "version": d["taskDefinition"].rsplit("/", 1)[-1],
                "images": images,
                "status": d.get("status"),
                "rolloutState": d.get("rolloutState"),
                "description": f"ECS deployment of {', '.join(images)}",
            })
        deploys.sort(key=lambda x: x["deployedAt"], reverse=True)
        return deploys
