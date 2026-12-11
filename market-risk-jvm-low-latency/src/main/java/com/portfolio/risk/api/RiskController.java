package com.portfolio.risk.api;

import com.portfolio.risk.core.RiskEngine;
import com.portfolio.risk.data.PortfolioLoader;
import org.springframework.core.io.ClassPathResource;
import org.springframework.http.HttpStatus;
import org.springframework.web.bind.annotation.GetMapping;
import org.springframework.web.bind.annotation.PostMapping;
import org.springframework.web.bind.annotation.RequestBody;
import org.springframework.web.bind.annotation.RequestMapping;
import org.springframework.web.bind.annotation.RestController;
import org.springframework.web.server.ResponseStatusException;

import java.io.IOException;
import java.io.InputStream;
import java.util.List;

/**
 * Small HTTP API over the risk engine.
 *
 * <p>JSON (de)serialisation allocates, as usual for a web layer; the
 * calculation itself runs on primitive arrays through a per-thread
 * {@link RiskEngine} so the hot loop stays allocation-free and no locking
 * is needed.
 */
@RestController
@RequestMapping("/risk")
public class RiskController {

    private final ThreadLocal<RiskEngine> engine = ThreadLocal.withInitial(RiskEngine::new);
    private final PortfolioLoader.Portfolio demoPortfolio;

    public RiskController() throws IOException {
        try (InputStream in = new ClassPathResource("positions.csv").getInputStream()) {
            this.demoPortfolio = PortfolioLoader.load(in);
        }
    }

    public record Position(String instrument, double quantity, double price, double beta) {
    }

    public record CalculateRequest(List<Position> positions, List<Double> shocks) {
    }

    public record CalculateResponse(double[] shocks, double[] scenarioPnl,
                                    double worstLoss, double deltaExposure, int positionCount) {
    }

    /** Runs the bundled synthetic portfolio through the default scenario grid. */
    @GetMapping("/demo")
    public CalculateResponse demo() {
        return run(demoPortfolio.quantity(), demoPortfolio.price(), demoPortfolio.beta(),
                RiskEngine.defaultShocks());
    }

    /** Calculates scenario risk for a caller-supplied synthetic portfolio. */
    @PostMapping("/calculate")
    public CalculateResponse calculate(@RequestBody CalculateRequest request) {
        if (request == null || request.positions() == null) {
            throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "positions is required");
        }
        int n = request.positions().size();
        double[] quantity = new double[n];
        double[] price = new double[n];
        double[] beta = new double[n];
        for (int i = 0; i < n; i++) {
            Position p = request.positions().get(i);
            if (p == null || !Double.isFinite(p.quantity()) || !Double.isFinite(p.price())
                    || !Double.isFinite(p.beta()) || p.price() < 0) {
                throw new ResponseStatusException(HttpStatus.BAD_REQUEST,
                        "position " + i + " has invalid numeric fields");
            }
            quantity[i] = p.quantity();
            price[i] = p.price();
            beta[i] = p.beta();
        }
        double[] shocks;
        if (request.shocks() == null || request.shocks().isEmpty()) {
            shocks = RiskEngine.defaultShocks();
        } else {
            shocks = new double[request.shocks().size()];
            for (int i = 0; i < shocks.length; i++) {
                Double s = request.shocks().get(i);
                if (s == null || !Double.isFinite(s)) {
                    throw new ResponseStatusException(HttpStatus.BAD_REQUEST, "shock " + i + " is invalid");
                }
                shocks[i] = s;
            }
        }
        return run(quantity, price, beta, shocks);
    }

    private CalculateResponse run(double[] quantity, double[] price, double[] beta, double[] shocks) {
        RiskEngine e = engine.get();
        double[] pnl = new double[shocks.length];
        double worstLoss = e.calculate(quantity, price, beta, shocks, pnl);
        double delta = e.deltaExposure(quantity, price, beta);
        return new CalculateResponse(shocks, pnl, worstLoss, delta, quantity.length);
    }
}
