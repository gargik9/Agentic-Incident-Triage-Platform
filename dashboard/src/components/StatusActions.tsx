import { useState } from "react";
import { updateIncident } from "../api/incidents";
import type { Incident, IncidentStatus } from "../api/types";

const NEXT_STATUS: Partial<Record<IncidentStatus, { next: IncidentStatus; label: string }>> = {
  TRIAGED: { next: "RESOLVED", label: "Mark resolved" },
};

export function StatusActions({ incident }: { incident: Incident }) {
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const action = NEXT_STATUS[incident.status];
  if (!action) return null;

  async function handleClick() {
    setSubmitting(true);
    setError(null);
    try {
      await updateIncident(incident.id, { status: action!.next });
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="status-actions">
      <button onClick={handleClick} disabled={submitting}>
        {submitting ? "Updating…" : action.label}
      </button>
      {error && <p className="error">{error}</p>}
    </div>
  );
}
