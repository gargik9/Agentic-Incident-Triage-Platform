export type Severity = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";
export type IncidentStatus = "OPEN" | "INVESTIGATING" | "TRIAGED" | "RESOLVED";

export interface Incident {
  id: string;
  alarmName: string;
  service: string;
  severity: Severity;
  description: string | null;
  status: IncidentStatus;
  rootCauseSummary: string | null;
  createdAt: string;
  updatedAt: string;
}

export interface IncidentUpdate {
  status?: IncidentStatus;
  rootCauseSummary?: string;
}
