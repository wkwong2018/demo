package com.portfolio.risk.data;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.List;

/**
 * Loads synthetic positions from CSV into primitive arrays.
 *
 * <p>CSV format (header required):
 * <pre>instrument,quantity,price,beta</pre>
 * Parsing allocates (strings, lists) — that is load-time work, deliberately
 * kept out of the calculation hot path. The returned arrays are what the
 * engine consumes.
 */
public final class PortfolioLoader {

    /** A loaded portfolio as parallel primitive arrays. */
    public record Portfolio(String[] instrument, double[] quantity, double[] price, double[] beta) {
        public int size() {
            return quantity.length;
        }
    }

    private PortfolioLoader() {
    }

    public static Portfolio load(InputStream in) throws IOException {
        List<String> instruments = new ArrayList<>();
        List<Double> quantities = new ArrayList<>();
        List<Double> prices = new ArrayList<>();
        List<Double> betas = new ArrayList<>();

        try (BufferedReader reader = new BufferedReader(new InputStreamReader(in, StandardCharsets.UTF_8))) {
            String line = reader.readLine(); // header
            if (line == null) {
                throw new IOException("empty CSV");
            }
            int lineNo = 1;
            while ((line = reader.readLine()) != null) {
                lineNo++;
                if (line.isBlank()) {
                    continue;
                }
                String[] parts = line.split(",");
                if (parts.length != 4) {
                    throw new IOException("line " + lineNo + ": expected 4 columns, got " + parts.length);
                }
                instruments.add(parts[0].trim());
                quantities.add(Double.parseDouble(parts[1].trim()));
                prices.add(Double.parseDouble(parts[2].trim()));
                betas.add(Double.parseDouble(parts[3].trim()));
            }
        }

        int n = instruments.size();
        double[] quantity = new double[n];
        double[] price = new double[n];
        double[] beta = new double[n];
        for (int i = 0; i < n; i++) {
            quantity[i] = quantities.get(i);
            price[i] = prices.get(i);
            beta[i] = betas.get(i);
        }
        return new Portfolio(instruments.toArray(new String[0]), quantity, price, beta);
    }
}
