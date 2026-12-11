package com.portfolio.risk.core;

import com.sun.management.ThreadMXBean;

import java.lang.management.ManagementFactory;
import java.util.Arrays;
import java.util.Random;

/**
 * Plain timing/allocation harness for the engine hot loop (not JMH).
 *
 * <p>Builds a synthetic portfolio of N positions, warms up, then measures
 * per-call latency percentiles and the bytes allocated by the measuring
 * thread across the measured loop (via {@link ThreadMXBean}). The latency
 * array itself is preallocated so measurement does not pollute the numbers.
 *
 * <p>Run after {@code mvn package}:
 * <pre>java -cp target/classes com.portfolio.risk.core.BenchmarkMain [positions] [iterations]</pre>
 *
 * <p>Limitations: single-threaded, no fork isolation, JIT state depends on
 * warmup length; numbers are indicative, not a substitute for JMH.
 */
public final class BenchmarkMain {

    public static void main(String[] args) {
        int positions = args.length > 0 ? Integer.parseInt(args[0]) : 1_000;
        int iterations = args.length > 1 ? Integer.parseInt(args[1]) : 20_000;

        Random random = new Random(42L);
        double[] quantity = new double[positions];
        double[] price = new double[positions];
        double[] beta = new double[positions];
        for (int i = 0; i < positions; i++) {
            quantity[i] = (random.nextInt(4001) - 2000);
            price[i] = 5.0 + random.nextDouble() * 200.0;
            beta[i] = 0.3 + random.nextDouble() * 1.7;
        }
        double[] shocks = RiskEngine.defaultShocks();
        double[] pnl = new double[shocks.length];
        RiskEngine engine = new RiskEngine();

        int warmup = Math.max(1_000, iterations / 5);
        double sink = 0.0;
        for (int i = 0; i < warmup; i++) {
            sink += engine.calculate(quantity, price, beta, shocks, pnl);
        }

        ThreadMXBean mx = (ThreadMXBean) ManagementFactory.getThreadMXBean();
        long threadId = Thread.currentThread().getId();
        long[] latenciesNs = new long[iterations];

        long allocatedBefore = mx.getThreadAllocatedBytes(threadId);
        for (int i = 0; i < iterations; i++) {
            long start = System.nanoTime();
            sink += engine.calculate(quantity, price, beta, shocks, pnl);
            latenciesNs[i] = System.nanoTime() - start;
        }
        long allocatedAfter = mx.getThreadAllocatedBytes(threadId);

        Arrays.sort(latenciesNs);
        System.out.printf("positions=%d scenarios=%d iterations=%d (warmup %d)%n",
                positions, shocks.length, iterations, warmup);
        System.out.printf("latency ns: p50=%d p95=%d p99=%d max=%d%n",
                latenciesNs[iterations / 2],
                latenciesNs[(int) (iterations * 0.95)],
                latenciesNs[(int) (iterations * 0.99)],
                latenciesNs[iterations - 1]);
        long allocated = allocatedAfter - allocatedBefore;
        System.out.printf("allocated during measured loop: %d bytes total, %.2f bytes/call%n",
                allocated, (double) allocated / iterations);
        System.out.printf("checksum (prevents dead-code elimination): %.2f%n", sink);
    }
}
