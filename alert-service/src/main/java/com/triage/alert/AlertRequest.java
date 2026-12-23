package com.triage.alert;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;

/** Body of the alarm webhook. */
public record AlertRequest(
        @NotBlank String alarmName,
        @NotBlank String service,
        @NotNull Severity severity,
        String description) {
}
