package com.triage.alert;

import static org.hamcrest.Matchers.hasSize;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

import com.fasterxml.jackson.databind.ObjectMapper;
import java.util.UUID;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

@SpringBootTest
@AutoConfigureMockMvc
class IncidentApiTest {

    private static final String ALERT = """
            {"alarmName": "orders-5xx-high", "service": "orders",
             "severity": "HIGH", "description": "5xx rate above 5% for 2 minutes"}
            """;

    @Autowired MockMvc mvc;
    @Autowired ObjectMapper json;
    @Autowired IncidentRepository repository;

    @BeforeEach
    void clean() {
        repository.deleteAll();
    }

    private String openIncident() throws Exception {
        String body = mvc.perform(post("/api/alerts").contentType(MediaType.APPLICATION_JSON).content(ALERT))
                .andExpect(status().isCreated())
                .andReturn().getResponse().getContentAsString();
        return json.readTree(body).get("id").asText();
    }

    @Test
    void alertOpensAnIncident() throws Exception {
        mvc.perform(post("/api/alerts").contentType(MediaType.APPLICATION_JSON).content(ALERT))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.id").exists())
                .andExpect(jsonPath("$.service").value("orders"))
                .andExpect(jsonPath("$.status").value("OPEN"));
    }

    @Test
    void alertWithoutServiceIsRejected() throws Exception {
        mvc.perform(post("/api/alerts").contentType(MediaType.APPLICATION_JSON)
                        .content("{\"alarmName\": \"x\", \"severity\": \"LOW\"}"))
                .andExpect(status().isBadRequest());
    }

    @Test
    void incidentsCanBeListedAndFilteredByStatus() throws Exception {
        openIncident();
        mvc.perform(get("/api/incidents")).andExpect(jsonPath("$", hasSize(1)));
        mvc.perform(get("/api/incidents").param("status", "RESOLVED")).andExpect(jsonPath("$", hasSize(0)));
    }

    @Test
    void agentCanRecordRootCause() throws Exception {
        String id = openIncident();
        mvc.perform(patch("/api/incidents/" + id).contentType(MediaType.APPLICATION_JSON)
                        .content("{\"status\": \"TRIAGED\", \"rootCauseSummary\": \"DB connection pool exhausted\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("TRIAGED"))
                .andExpect(jsonPath("$.rootCauseSummary").value("DB connection pool exhausted"));
        mvc.perform(get("/api/incidents/" + id))
                .andExpect(jsonPath("$.alarmName").value("orders-5xx-high"))
                .andExpect(jsonPath("$.status").value("TRIAGED"));
    }

    @Test
    void unknownIncidentReturns404() throws Exception {
        mvc.perform(get("/api/incidents/" + UUID.randomUUID())).andExpect(status().isNotFound());
    }
}
