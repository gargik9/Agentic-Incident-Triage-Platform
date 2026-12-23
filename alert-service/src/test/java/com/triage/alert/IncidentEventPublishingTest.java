package com.triage.alert;

import static org.assertj.core.api.Assertions.assertThat;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.never;
import static org.mockito.Mockito.verify;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import org.mockito.ArgumentCaptor;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.context.bean.override.mockito.MockitoBean;
import org.springframework.test.web.servlet.MockMvc;
import software.amazon.awssdk.services.sqs.SqsClient;
import software.amazon.awssdk.services.sqs.model.SendMessageRequest;

@SpringBootTest(properties = {
        "triage.events.sqs.enabled=true",
        "triage.events.sqs.queue-url=http://localhost:9324/000000000000/incident-events",
        "triage.events.sqs.region=us-east-1"})
@AutoConfigureMockMvc
class IncidentEventPublishingTest {

    @Autowired MockMvc mvc;
    @Autowired ObjectMapper json;
    @MockitoBean SqsClient sqs;

    @Test
    void openingAnIncidentPublishesAnEventToSqs() throws Exception {
        String body = mvc.perform(post("/api/alerts").contentType(MediaType.APPLICATION_JSON)
                        .content("""
                                {"alarmName": "orders-5xx-high", "service": "orders",
                                 "severity": "HIGH", "description": "5xx rate above 5%"}
                                """))
                .andExpect(status().isCreated())
                .andReturn().getResponse().getContentAsString();
        String id = json.readTree(body).get("id").asText();

        ArgumentCaptor<SendMessageRequest> captor = ArgumentCaptor.forClass(SendMessageRequest.class);
        verify(sqs).sendMessage(captor.capture());
        SendMessageRequest sent = captor.getValue();

        assertThat(sent.queueUrl()).endsWith("/incident-events");
        JsonNode event = json.readTree(sent.messageBody());
        assertThat(event.get("type").asText()).isEqualTo("incident.opened");
        assertThat(event.get("incidentId").asText()).isEqualTo(id);
        assertThat(event.get("service").asText()).isEqualTo("orders");
        assertThat(sent.messageAttributes().get("type").stringValue()).isEqualTo("incident.opened");
    }

    @Test
    void invalidAlertPublishesNothing() throws Exception {
        mvc.perform(post("/api/alerts").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"alarmName\": \"x\", \"severity\": \"LOW\"}"))
                .andExpect(status().isBadRequest());
        verify(sqs, never()).sendMessage(any(SendMessageRequest.class));
    }
}
