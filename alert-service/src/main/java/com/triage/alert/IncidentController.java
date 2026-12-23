package com.triage.alert;

import jakarta.validation.Valid;
import java.net.URI;
import java.util.List;
import java.util.UUID;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PatchMapping;
import org.springframework.web.bind.annotation.PathVariable;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RequestParam;
import org.springframework.web.bind.annotation.RestController;

@RestController
@RequestMapping("/api")
public class IncidentController {

    private final IncidentService service;

    public IncidentController(IncidentService service) {
        this.service = service;
    }

    /** Webhook: an alarm fired, so open an incident for it. */
    @PostMapping("/alerts")
    public ResponseEntity<Incident> receiveAlert(@Valid @RequestBody AlertRequest alert) {
        Incident incident = service.openFromAlert(alert);
        return ResponseEntity.created(URI.create("/api/incidents/" + incident.getId())).body(incident);
    }

    @GetMapping("/incidents")
    public List<Incident> list(@RequestParam(required = false) IncidentStatus status) {
        return service.list(status);
    }

    @GetMapping("/incidents/{id}")
    public Incident get(@PathVariable UUID id) {
        return service.get(id);
    }

    /** Used by the agent service to record its progress and findings. */
    @PatchMapping("/incidents/{id}")
    public Incident update(@PathVariable UUID id, @RequestBody IncidentUpdateRequest update) {
        return service.update(id, update);
    }
}
