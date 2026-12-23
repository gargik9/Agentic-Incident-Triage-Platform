package com.triage.alert.events;

import com.fasterxml.jackson.core.JsonProcessingException;
import com.fasterxml.jackson.databind.ObjectMapper;
import java.util.Map;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.transaction.event.TransactionPhase;
import org.springframework.transaction.event.TransactionalEventListener;
import software.amazon.awssdk.core.exception.SdkException;
import software.amazon.awssdk.services.sqs.SqsClient;
import software.amazon.awssdk.services.sqs.model.MessageAttributeValue;
import software.amazon.awssdk.services.sqs.model.SendMessageRequest;

/**
 * Forwards incident events to SQS. It runs only after the database transaction
 * commits, so the agent never receives an id for an incident that was rolled back.
 */
public class SqsIncidentEventRelay {

    private static final Logger log = LoggerFactory.getLogger(SqsIncidentEventRelay.class);

    private final SqsClient sqs;
    private final String queueUrl;
    private final ObjectMapper json;

    public SqsIncidentEventRelay(SqsClient sqs, String queueUrl, ObjectMapper json) {
        this.sqs = sqs;
        this.queueUrl = queueUrl;
        this.json = json;
    }

    @TransactionalEventListener(phase = TransactionPhase.AFTER_COMMIT)
    public void onIncidentOpened(IncidentOpenedEvent event) {
        try {
            sqs.sendMessage(SendMessageRequest.builder()
                    .queueUrl(queueUrl)
                    .messageBody(json.writeValueAsString(event))
                    .messageAttributes(Map.of("type", MessageAttributeValue.builder()
                            .dataType("String").stringValue(event.type()).build()))
                    .build());
            log.info("Published {} for incident {}", event.type(), event.incidentId());
        } catch (JsonProcessingException | SdkException e) {
            // The incident is already saved; failing the webhook now would make the
            // alarm source retry and open a duplicate. Log it and move on. A
            // transactional outbox would close this gap (see README, "Next steps").
            log.error("Failed to publish {} for incident {}", event.type(), event.incidentId(), e);
        }
    }
}
