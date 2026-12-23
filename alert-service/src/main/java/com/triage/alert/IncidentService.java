package com.triage.alert;

import com.triage.alert.events.IncidentOpenedEvent;
import java.util.List;
import java.util.UUID;
import org.springframework.context.ApplicationEventPublisher;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

@Service
public class IncidentService {

    private final IncidentRepository repository;
    private final ApplicationEventPublisher events;

    public IncidentService(IncidentRepository repository, ApplicationEventPublisher events) {
        this.repository = repository;
        this.events = events;
    }

    @Transactional
    public Incident openFromAlert(AlertRequest alert) {
        Incident incident = repository.save(new Incident(
                alert.alarmName(), alert.service(), alert.severity(), alert.description()));
        // Delivered to listeners after commit (see SqsIncidentEventRelay).
        events.publishEvent(IncidentOpenedEvent.from(incident));
        return incident;
    }

    @Transactional(readOnly = true)
    public List<Incident> list(IncidentStatus status) {
        return status == null
                ? repository.findAllByOrderByCreatedAtDesc()
                : repository.findByStatusOrderByCreatedAtDesc(status);
    }

    @Transactional(readOnly = true)
    public Incident get(UUID id) {
        return repository.findById(id).orElseThrow(() -> new IncidentNotFoundException(id));
    }

    @Transactional
    public Incident update(UUID id, IncidentUpdateRequest update) {
        Incident incident = get(id);
        if (update.status() != null) {
            incident.setStatus(update.status());
        }
        if (update.rootCauseSummary() != null) {
            incident.setRootCauseSummary(update.rootCauseSummary());
        }
        return repository.save(incident);
    }
}
