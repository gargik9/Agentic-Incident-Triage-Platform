package com.triage.alert;

import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Configuration;
import org.springframework.web.servlet.config.annotation.CorsRegistry;
import org.springframework.web.servlet.config.annotation.WebMvcConfigurer;

/**
 * The dashboard runs in the browser, not the Docker network, so it calls this API
 * from a different origin (http://localhost:5173 by default) and needs CORS.
 */
@Configuration
@EnableConfigurationProperties(DashboardProperties.class)
public class WebConfig implements WebMvcConfigurer {

    private final DashboardProperties props;

    public WebConfig(DashboardProperties props) {
        this.props = props;
    }

    @Override
    public void addCorsMappings(CorsRegistry registry) {
        registry.addMapping("/api/**")
                .allowedOrigins(props.allowedOrigin())
                .allowedMethods("GET", "PATCH")
                .allowedHeaders("Content-Type");
    }
}
