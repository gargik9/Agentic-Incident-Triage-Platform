"""Sample data for running the agent without AWS.

Each fixtures/<service>.json describes one failure scenario. Times are given as
"minutes ago" and turned into real timestamps when read, so the data always
looks like it just happened.
"""

import json
from datetime import datetime, timedelta, timezone
from pathlib import Path


class LocalDataSource:
    def __init__(self, fixtures_dir: str | Path):
        self.dir = Path(fixtures_dir)

    def _scenario(self, service: str) -> dict:
        path = self.dir / f"{Path(service).name}.json"  # .name blocks path traversal
        if not path.is_file():
            return {}
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _at(minutes_ago: float) -> str:
        t = datetime.now(timezone.utc) - timedelta(minutes=minutes_ago)
        return t.replace(microsecond=0).isoformat()

    def query_logs(self, service: str, contains: str, minutes: int) -> list[dict]:
        lines = [
            line for line in self._scenario(service).get("logs", [])
            if line["minutesAgo"] <= minutes
            and (not contains or contains.lower() in (line["level"] + " " + line["message"]).lower())
        ]
        lines.sort(key=lambda line: line["minutesAgo"])  # newest first
        return [
            {"timestamp": self._at(line["minutesAgo"]), "level": line["level"], "message": line["message"]}
            for line in lines[:50]
        ]

    def get_metric(self, service: str, metric: str, minutes: int) -> dict:
        series = self._scenario(service).get("metrics", {}).get(metric)
        if not series:
            return {"metric": metric, "unit": None, "datapoints": [], "note": "no data for this metric"}
        points = sorted((p for p in series["points"] if p[0] <= minutes), key=lambda p: -p[0])
        return {
            "metric": metric,
            "unit": series["unit"],
            "datapoints": [{"timestamp": self._at(m), "value": v} for m, v in points],  # oldest first
        }

    def list_deploys(self, service: str, hours: int) -> list[dict]:
        deploys = [d for d in self._scenario(service).get("deploys", []) if d["minutesAgo"] <= hours * 60]
        deploys.sort(key=lambda d: d["minutesAgo"])
        return [
            {"deployedAt": self._at(d["minutesAgo"]), "version": d["version"],
             "author": d.get("author"), "description": d.get("description")}
            for d in deploys
        ]
