package com.portfolio.risk;

import com.portfolio.risk.core.RiskEngine;
import com.portfolio.risk.data.PortfolioLoader;
import org.springframework.boot.SpringApplication;
import org.springframework.boot.autoconfigure.SpringBootApplication;
import org.springframework.core.io.ClassPathResource;

import java.io.InputStream;

/**
 * Entry point.
 *
 * <ul>
 *   <li>No arguments: starts the Spring Boot HTTP API on port 8080.</li>
 *   <li>{@code demo}: runs the bundled synthetic portfolio through the
 *       default scenario grid and prints the table shown in the README,
 *       then exits.</li>
 * </ul>
 */
@SpringBootApplication
public class RiskApplication {

    public static void main(String[] args) throws Exception {
        if (args.length > 0 && args[0].equals("demo")) {
            runDemo();
            return;
        }
        SpringApplication.run(RiskApplication.class, args);
    }

    static void runDemo() throws Exception {
        PortfolioLoader.Portfolio portfolio;
        try (InputStream in = new ClassPathResource("positions.csv").getInputStream()) {
            portfolio = PortfolioLoader.load(in);
        }
        RiskEngine engine = new RiskEngine();
        double[] shocks = RiskEngine.defaultShocks();
        double[] pnl = new double[shocks.length];
        double worstLoss = engine.calculate(portfolio.quantity(), portfolio.price(), portfolio.beta(),
                shocks, pnl);
        double delta = engine.deltaExposure(portfolio.quantity(), portfolio.price(), portfolio.beta());

        System.out.printf("Synthetic portfolio: %d positions%n", portfolio.size());
        System.out.printf("Delta exposure (sum qty*price*beta): %.2f%n", delta);
        System.out.println("Scenario P&L (factor shock -> portfolio P&L):");
        for (int i = 0; i < shocks.length; i++) {
            System.out.printf("  %+6.1f%%  %12.2f%n", shocks[i] * 100.0, pnl[i]);
        }
        System.out.printf("Worst scenario loss: %.2f%n", worstLoss);
    }
}
