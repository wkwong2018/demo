package com.portfolio.risk.core;

import com.portfolio.risk.data.PortfolioLoader;
import org.junit.jupiter.api.Test;

import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;

import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;

class PortfolioLoaderTest {

    @Test
    void parsesCsvIntoPrimitiveArrays() throws IOException {
        String csv = """
                instrument,quantity,price,beta
                SYN-A,100,50.0,1.0
                SYN-B,-40,25.0,0.5
                """;
        PortfolioLoader.Portfolio p = PortfolioLoader.load(
                new ByteArrayInputStream(csv.getBytes(StandardCharsets.UTF_8)));

        assertEquals(2, p.size());
        assertArrayEquals(new String[]{"SYN-A", "SYN-B"}, p.instrument());
        assertArrayEquals(new double[]{100.0, -40.0}, p.quantity());
        assertArrayEquals(new double[]{50.0, 25.0}, p.price());
        assertArrayEquals(new double[]{1.0, 0.5}, p.beta());
    }

    @Test
    void rejectsMalformedRows() {
        String csv = """
                instrument,quantity,price,beta
                SYN-A,100,50.0
                """;
        assertThrows(IOException.class, () -> PortfolioLoader.load(
                new ByteArrayInputStream(csv.getBytes(StandardCharsets.UTF_8))));
    }
}
