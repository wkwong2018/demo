package com.portfolio.risk.api;

import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.AutoConfigureMockMvc;
import org.springframework.boot.test.context.SpringBootTest;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@SpringBootTest
@AutoConfigureMockMvc
class RiskControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @Test
    void demoEndpointReturnsBundledPortfolioRisk() throws Exception {
        mockMvc.perform(get("/risk/demo"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.positionCount").value(12))
                .andExpect(jsonPath("$.scenarioPnl.length()").value(7))
                .andExpect(jsonPath("$.worstLoss").isNumber())
                .andExpect(jsonPath("$.deltaExposure").isNumber());
    }

    @Test
    void calculateEndpointMatchesHandCalculation() throws Exception {
        String body = """
                {
                  "positions": [
                    {"instrument": "SYN-A", "quantity": 100, "price": 50.0, "beta": 1.0},
                    {"instrument": "SYN-B", "quantity": -40, "price": 25.0, "beta": 0.5}
                  ],
                  "shocks": [-0.10, 0.10]
                }
                """;
        mockMvc.perform(post("/risk/calculate")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(body))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.scenarioPnl[0]").value(-450.0))
                .andExpect(jsonPath("$.scenarioPnl[1]").value(450.0))
                .andExpect(jsonPath("$.worstLoss").value(450.0))
                .andExpect(jsonPath("$.deltaExposure").value(4500.0))
                .andExpect(jsonPath("$.positionCount").value(2));
    }

    @Test
    void calculateEndpointRejectsNegativePrice() throws Exception {
        String body = """
                {
                  "positions": [
                    {"instrument": "SYN-A", "quantity": 100, "price": -50.0, "beta": 1.0}
                  ]
                }
                """;
        mockMvc.perform(post("/risk/calculate")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(body))
                .andExpect(status().isBadRequest());
    }

    @Test
    void calculateEndpointUsesDefaultShocksWhenOmitted() throws Exception {
        String body = """
                {
                  "positions": [
                    {"instrument": "SYN-A", "quantity": 100, "price": 50.0, "beta": 1.0}
                  ]
                }
                """;
        mockMvc.perform(post("/risk/calculate")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(body))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.scenarioPnl.length()").value(7))
                .andExpect(jsonPath("$.worstLoss").value(1000.0));
    }
}
