package com.triage.alert.events;

import org.springframework.boot.context.properties.ConfigurationProperties;

/**
 * @param enabled  publish incident events to SQS
 * @param queueUrl full queue URL
 * @param endpoint override for a local SQS-compatible server (ElasticMQ); blank on AWS
 * @param region   AWS region
 */
@ConfigurationProperties(prefix = "triage.events.sqs")
public record SqsProperties(boolean enabled, String queueUrl, String endpoint, String region) {
}
