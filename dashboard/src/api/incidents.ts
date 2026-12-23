import type { Incident, IncidentStatus, IncidentUpdate } from "./types";

const BASE_URL = import.meta.env.VITE_ALERT_SERVICE_URL ?? "http://localhost:8080";

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    headers: { "Content-Type": "application/json" },
    ...init,
  });
  if (!res.ok) {
    throw new Error(`${init?.method ?? "GET"} ${path} failed: ${res.status} ${res.statusText}`);
  }
  return res.json() as Promise<T>;
}

export function listIncidents(status?: IncidentStatus): Promise<Incident[]> {
  return request<Incident[]>(`/api/incidents${status ? `?status=${status}` : ""}`);
}

export function getIncident(id: string): Promise<Incident> {
  return request<Incident>(`/api/incidents/${id}`);
}

export function updateIncident(id: string, update: IncidentUpdate): Promise<Incident> {
  return request<Incident>(`/api/incidents/${id}`, {
    method: "PATCH",
    body: JSON.stringify(update),
  });
}
