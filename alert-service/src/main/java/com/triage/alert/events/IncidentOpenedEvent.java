package com.triage.alert.events;

import com.triage.alert.Incident;
import com.triage.alert.Severity;
import java.time.Instant;
import java.util.UUID;

/**
 * Published when an alarm opens a new incident. This is the message body the
 * agent service receives over SQS, so keep it backwards compatible.
 */
public record IncidentOpenedEvent(
        String type,
        UUID incidentId,
        String alarmName,
        String service,
        Severity severity,
        String description,
        Instant createdAt) {

    public static final String TYPE = "incident.opened";

    public static IncidentOpenedEvent from(Incident incident) {
        return new IncidentOpenedEvent(TYPE, incident.getId(), incident.getAlarmName(),
                incident.getService(), incident.getSeverity(), incident.getDescription(),
                incident.getCreatedAt());
    }
}
