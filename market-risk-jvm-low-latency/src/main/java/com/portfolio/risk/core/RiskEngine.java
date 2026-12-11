package com.portfolio.risk.core;

/**
 * Allocation-conscious scenario risk engine.
 *
 * <p>Model: each position has a quantity, a price and a factor beta. For a
 * scenario factor shock {@code s} (e.g. -0.10 for -10%), the position's
 * percentage move is {@code beta * s}, capped to [{@link #MIN_MOVE},
 * {@link #MAX_MOVE}] so a single scenario cannot move a position by more
 * than 50%. Scenario P&amp;L is the sum over positions of
 * {@code quantity * price * move}. The headline risk number is the worst
 * scenario loss (the largest loss across the scenario grid, floored at 0),
 * reported together with the portfolio delta exposure
 * {@code sum(quantity * price * beta)}.
 *
 * <p>Hot-path design (the {@link #calculate} loop):
 * <ul>
 *   <li>Positions live in primitive {@code double[]} arrays (structure of
 *       arrays), so the loop touches contiguous memory and never boxes.</li>
 *   <li>Results are written into caller-owned, preallocated arrays. The
 *       engine allocates nothing inside the loop: no objects, no iterators,
 *       no streams, no string work.</li>
 *   <li>Per-position notional ({@code quantity * price}) is precomputed
 *       once per calculation into a reusable scratch array, so the
 *       scenario loop is one multiply-add per position per scenario plus
 *       the cap branch.</li>
 * </ul>
 *
 * <p>This is "low-allocation", not a zero-GC claim: allocation happens at
 * load time and in the HTTP/JSON layer. The benchmark harness measures the
 * engine loop's allocation directly (see BenchmarkMain and
 * TESTING_REPORT.md).
 *
 * <p>Instances are <b>not</b> thread-safe: each thread that calls
 * {@link #calculate} should own its engine (or synchronise externally).
 * The Spring layer keeps one engine per request thread via ThreadLocal.
 */
public final class RiskEngine {

    /** Largest single-scenario percentage loss applied to a position. */
    public static final double MIN_MOVE = -0.50;
    /** Largest single-scenario percentage gain applied to a position. */
    public static final double MAX_MOVE = 0.50;

    /** Reusable scratch: quantity * price (notional) per position. */
    private double[] notional = new double[0];

    /**
     * Computes scenario P&amp;L for every shock in {@code shocks}.
     *
     * @param quantity    position quantities (negative = short)
     * @param price       position prices, same length as {@code quantity}
     * @param beta        position factor betas, same length
     * @param shocks      scenario factor shocks, e.g. -0.10 for -10%
     * @param scenarioPnl output array, length &gt;= shocks.length; filled
     *                    with the portfolio P&amp;L per scenario
     * @return worst scenario loss across the grid, floored at 0
     */
    public double calculate(double[] quantity, double[] price, double[] beta,
                            double[] shocks, double[] scenarioPnl) {
        int n = quantity.length;
        if (price.length != n || beta.length != n) {
            throw new IllegalArgumentException("quantity, price and beta must have equal length");
        }
        if (scenarioPnl.length < shocks.length) {
            throw new IllegalArgumentException("scenarioPnl output array is too small");
        }
        if (notional.length < n) {
            notional = new double[n];
        }
        for (int i = 0; i < n; i++) {
            notional[i] = quantity[i] * price[i];
        }

        double worstLoss = 0.0;
        for (int s = 0; s < shocks.length; s++) {
            double shock = shocks[s];
            double pnl = 0.0;
            for (int i = 0; i < n; i++) {
                double move = beta[i] * shock;
                if (move < MIN_MOVE) {
                    move = MIN_MOVE;
                } else if (move > MAX_MOVE) {
                    move = MAX_MOVE;
                }
                pnl += notional[i] * move;
            }
            scenarioPnl[s] = pnl;
            if (-pnl > worstLoss) {
                worstLoss = -pnl;
            }
        }
        return worstLoss;
    }

    /** Portfolio delta exposure: sum(quantity * price * beta). */
    public double deltaExposure(double[] quantity, double[] price, double[] beta) {
        int n = quantity.length;
        if (price.length != n || beta.length != n) {
            throw new IllegalArgumentException("quantity, price and beta must have equal length");
        }
        double sum = 0.0;
        for (int i = 0; i < n; i++) {
            sum += quantity[i] * price[i] * beta[i];
        }
        return sum;
    }

    /** Default scenario grid: factor shocks from -20% to +20%. */
    public static double[] defaultShocks() {
        return new double[]{-0.20, -0.10, -0.05, 0.0, 0.05, 0.10, 0.20};
    }
}
