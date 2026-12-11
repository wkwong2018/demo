package com.portfolio.risk.core;

import com.sun.management.ThreadMXBean;
import org.junit.jupiter.api.Test;

import java.lang.management.ManagementFactory;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

class RiskEngineTest {

    private static final double EPS = 1e-9;

    @Test
    void twoPositionPortfolioMatchesHandCalculation() {
        // A: 100 x 50, beta 1.0 -> notional 5000
        // B: -40 x 25, beta 0.5 -> notional -1000
        double[] quantity = {100.0, -40.0};
        double[] price = {50.0, 25.0};
        double[] beta = {1.0, 0.5};
        double[] shocks = {-0.10, 0.10};
        double[] pnl = new double[shocks.length];

        RiskEngine engine = new RiskEngine();
        double worstLoss = engine.calculate(quantity, price, beta, shocks, pnl);

        // -10%: A -500, B +50 -> -450. +10%: A +500, B -50 -> +450.
        assertEquals(-450.0, pnl[0], EPS);
        assertEquals(450.0, pnl[1], EPS);
        assertEquals(450.0, worstLoss, EPS);
        // Delta: 5000*1.0 + (-1000)*0.5 = 4500
        assertEquals(4500.0, engine.deltaExposure(quantity, price, beta), EPS);
    }

    @Test
    void moveIsCappedAtFiftyPercent() {
        double[] quantity = {10.0};
        double[] price = {100.0};
        double[] beta = {2.0};
        double[] shocks = {-0.40, 0.40};
        double[] pnl = new double[shocks.length];

        double worstLoss = new RiskEngine().calculate(quantity, price, beta, shocks, pnl);

        // Uncapped move would be -80% / +80%; capped to -50% / +50% of 1000.
        assertEquals(-500.0, pnl[0], EPS);
        assertEquals(500.0, pnl[1], EPS);
        assertEquals(500.0, worstLoss, EPS);
    }

    @Test
    void emptyPortfolioProducesZeros() {
        double[] empty = new double[0];
        double[] shocks = RiskEngine.defaultShocks();
        double[] pnl = new double[shocks.length];

        RiskEngine engine = new RiskEngine();
        double worstLoss = engine.calculate(empty, empty, empty, shocks, pnl);

        for (double v : pnl) {
            assertEquals(0.0, v, EPS);
        }
        assertEquals(0.0, worstLoss, EPS);
        assertEquals(0.0, engine.deltaExposure(empty, empty, empty), EPS);
    }

    @Test
    void zeroShockProducesZeroPnl() {
        double[] quantity = {500.0};
        double[] price = {20.0};
        double[] beta = {1.2};
        double[] pnl = new double[1];

        double worstLoss = new RiskEngine().calculate(quantity, price, beta, new double[]{0.0}, pnl);

        assertEquals(0.0, pnl[0], EPS);
        assertEquals(0.0, worstLoss, EPS);
    }

    @Test
    void worstLossIsFlooredAtZeroWhenAllScenariosGain() {
        // Short position gains in the only (down) scenario.
        double[] quantity = {-100.0};
        double[] price = {10.0};
        double[] beta = {1.0};
        double[] pnl = new double[1];

        double worstLoss = new RiskEngine().calculate(quantity, price, beta, new double[]{-0.10}, pnl);

        assertEquals(100.0, pnl[0], EPS);
        assertEquals(0.0, worstLoss, EPS);
    }

    @Test
    void engineInstanceIsReusableAcrossPortfolioSizes() {
        RiskEngine engine = new RiskEngine();
        double[] pnl = new double[1];

        engine.calculate(new double[]{1, 2, 3}, new double[]{10, 10, 10},
                new double[]{1, 1, 1}, new double[]{0.10}, pnl);
        assertEquals(6.0, pnl[0], EPS);

        // Smaller portfolio after a larger one must not leak stale scratch.
        engine.calculate(new double[]{5}, new double[]{10}, new double[]{1},
                new double[]{0.10}, pnl);
        assertEquals(5.0, pnl[0], EPS);
    }

    @Test
    void mismatchedArrayLengthsAreRejected() {
        RiskEngine engine = new RiskEngine();
        assertThrows(IllegalArgumentException.class, () ->
                engine.calculate(new double[]{1, 2}, new double[]{10}, new double[]{1, 1},
                        new double[]{0.1}, new double[1]));
        assertThrows(IllegalArgumentException.class, () ->
                engine.calculate(new double[]{1}, new double[]{10}, new double[]{1},
                        new double[]{0.1, 0.2}, new double[1]));
    }

    @Test
    void hotLoopAllocatesAlmostNothing() {
        int n = 100;
        double[] quantity = new double[n];
        double[] price = new double[n];
        double[] beta = new double[n];
        for (int i = 0; i < n; i++) {
            quantity[i] = i - 50;
            price[i] = 10.0 + i;
            beta[i] = 0.5 + (i % 7) * 0.1;
        }
        double[] shocks = RiskEngine.defaultShocks();
        double[] pnl = new double[shocks.length];
        RiskEngine engine = new RiskEngine();

        double sink = 0.0;
        for (int i = 0; i < 5_000; i++) { // warmup: JIT + scratch sizing
            sink += engine.calculate(quantity, price, beta, shocks, pnl);
        }

        ThreadMXBean mx = (ThreadMXBean) ManagementFactory.getThreadMXBean();
        long threadId = Thread.currentThread().getId();
        int iterations = 10_000;
        long before = mx.getThreadAllocatedBytes(threadId);
        for (int i = 0; i < iterations; i++) {
            sink += engine.calculate(quantity, price, beta, shocks, pnl);
        }
        long allocated = mx.getThreadAllocatedBytes(threadId) - before;

        assertTrue(sink != 0.0, "sink guards against dead-code elimination");
        double bytesPerCall = (double) allocated / iterations;
        assertTrue(bytesPerCall < 128.0,
                "expected near-zero allocation in hot loop, got " + bytesPerCall + " bytes/call");
    }
}
