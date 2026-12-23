import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { listIncidents } from "../api/incidents";
import type { Incident, IncidentStatus } from "../api/types";
import { usePolling } from "../hooks/usePolling";
import { SeverityBadge } from "../components/SeverityBadge";
import { StatusBadge } from "../components/StatusBadge";

const STATUSES: IncidentStatus[] = ["OPEN", "INVESTIGATING", "TRIAGED", "RESOLVED"];

type SortField = "alarmName" | "service" | "severity" | "status" | "createdAt";

export default function IncidentListPage() {
  const [statusFilter, setStatusFilter] = useState<IncidentStatus | "">("");
  const [sortField, setSortField] = useState<SortField>("createdAt");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");

  const { data, error, loading } = usePolling(
    () => listIncidents(statusFilter || undefined),
    [statusFilter],
  );

  const incidents = useMemo(() => {
    if (!data) return [];
    const sorted = [...data].sort((a, b) => {
      const av = a[sortField];
      const bv = b[sortField];
      return av < bv ? -1 : av > bv ? 1 : 0;
    });
    if (sortDir === "desc") sorted.reverse();
    return sorted;
  }, [data, sortField, sortDir]);

  function toggleSort(field: SortField) {
    if (field === sortField) {
      setSortDir((d) => (d === "asc" ? "desc" : "asc"));
    } else {
      setSortField(field);
      setSortDir("asc");
    }
  }

  function sortIndicator(field: SortField) {
    if (field !== sortField) return "";
    return sortDir === "asc" ? " ▲" : " ▼";
  }

  return (
    <div className="page">
      <h1>Incidents</h1>

      <div className="toolbar">
        <label>
          Status:{" "}
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value as IncidentStatus | "")}
          >
            <option value="">All</option>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>
      </div>

      {error && <p className="error">Failed to load incidents: {error.message}</p>}
      {loading && !data && <p>Loading…</p>}

      {data && (
        <table>
          <thead>
            <tr>
              <th onClick={() => toggleSort("alarmName")}>Alarm{sortIndicator("alarmName")}</th>
              <th onClick={() => toggleSort("service")}>Service{sortIndicator("service")}</th>
              <th onClick={() => toggleSort("severity")}>Severity{sortIndicator("severity")}</th>
              <th onClick={() => toggleSort("status")}>Status{sortIndicator("status")}</th>
              <th onClick={() => toggleSort("createdAt")}>Created{sortIndicator("createdAt")}</th>
            </tr>
          </thead>
          <tbody>
            {incidents.length === 0 && (
              <tr>
                <td colSpan={5} className="empty">
                  No incidents.
                </td>
              </tr>
            )}
            {incidents.map((incident: Incident) => (
              <tr key={incident.id}>
                <td>
                  <Link to={`/incidents/${incident.id}`}>{incident.alarmName}</Link>
                </td>
                <td>{incident.service}</td>
                <td>
                  <SeverityBadge severity={incident.severity} />
                </td>
                <td>
                  <StatusBadge status={incident.status} />
                </td>
                <td>{new Date(incident.createdAt).toLocaleString()}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </div>
  );
}
