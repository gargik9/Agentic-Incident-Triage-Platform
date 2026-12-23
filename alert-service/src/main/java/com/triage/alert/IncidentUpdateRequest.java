package com.triage.alert;

/** Partial update: any field left null is not changed. */
public record IncidentUpdateRequest(IncidentStatus status, String rootCauseSummary) {
}
