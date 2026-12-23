import { Link, useParams } from "react-router-dom";
import { getIncident } from "../api/incidents";
import { usePolling } from "../hooks/usePolling";
import { SeverityBadge } from "../components/SeverityBadge";
import { StatusBadge } from "../components/StatusBadge";
import { StatusActions } from "../components/StatusActions";

export default function IncidentDetailPage() {
  const { id } = useParams<{ id: string }>();
  const { data: incident, error, loading } = usePolling(() => getIncident(id!), [id]);

  return (
    <div className="page">
      <p>
        <Link to="/">← Back to incidents</Link>
      </p>

      {error && <p className="error">Failed to load incident: {error.message}</p>}
      {loading && !incident && <p>Loading…</p>}

      {incident && (
        <>
          <h1>{incident.alarmName}</h1>
          <div className="detail-meta">
            <SeverityBadge severity={incident.severity} />
            <StatusBadge status={incident.status} />
            <span className="service">{incident.service}</span>
          </div>

          <p className="description">{incident.description || "No description."}</p>

          <dl className="timestamps">
            <dt>Created</dt>
            <dd>{new Date(incident.createdAt).toLocaleString()}</dd>
            <dt>Updated</dt>
            <dd>{new Date(incident.updatedAt).toLocaleString()}</dd>
          </dl>

          <h2>Root cause</h2>
          <pre className="root-cause">{incident.rootCauseSummary ?? "Not triaged yet."}</pre>

          <StatusActions incident={incident} />
        </>
      )}
    </div>
  );
}
