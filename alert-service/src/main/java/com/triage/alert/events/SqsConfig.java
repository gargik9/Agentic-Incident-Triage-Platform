package com.triage.alert.events;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.net.URI;
import org.springframework.boot.autoconfigure.condition.ConditionalOnMissingBean;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.boot.context.properties.EnableConfigurationProperties;
import org.springframework.context.annotation.Bean;
import org.springframework.context.annotation.Configuration;
import org.springframework.util.StringUtils;
import software.amazon.awssdk.regions.Region;
import software.amazon.awssdk.services.sqs.SqsClient;
import software.amazon.awssdk.services.sqs.SqsClientBuilder;

@Configuration
@EnableConfigurationProperties(SqsProperties.class)
@ConditionalOnProperty(prefix = "triage.events.sqs", name = "enabled", havingValue = "true")
public class SqsConfig {

    /** Credentials come from the default chain: env vars locally, the task role on ECS. */
    @Bean
    @ConditionalOnMissingBean
    SqsClient sqsClient(SqsProperties props) {
        SqsClientBuilder builder = SqsClient.builder().region(Region.of(props.region()));
        if (StringUtils.hasText(props.endpoint())) {
            builder.endpointOverride(URI.create(props.endpoint()));
        }
        return builder.build();
    }

    @Bean
    SqsIncidentEventRelay sqsIncidentEventRelay(SqsClient sqs, SqsProperties props, ObjectMapper json) {
        return new SqsIncidentEventRelay(sqs, props.queueUrl(), json);
    }
}
