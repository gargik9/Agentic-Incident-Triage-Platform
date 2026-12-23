package com.triage.alert;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * @param allowedOrigin browser origin allowed to call this API via CORS (the dashboard's dev server)
 */
@ConfigurationProperties(prefix = "triage.dashboard")
public record DashboardProperties(String allowedOrigin) {
}
