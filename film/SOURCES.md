# What the film shows

The houses, trucks, disks and data blocks are illustrations. The movie compresses time. Its opening map has 20 streets of 50 houses, one per database. A gold door records an acknowledged event. Green marks a completed check. The lights accumulate so viewers can see the final score.

## The 1,000-database test

- [Seed](../results/scale/loaded.json) records the row count, active part bytes, part count and elapsed time per database. These are synthetic data. The sum of active part bytes excludes the separate archive, the filesystem and other overhead.
- [Delivery](../results/scale/sent.json) and [readback](../results/scale/verified.json) provide the order in which the client recorded completed requests. Requests overlap. Their spacing on screen is illustrative. Each read checks the total, marker count and customer-specific marker value. The [worker counters](../results/scale/ingest.json) cover the marker phase only. Parked, empty engines and control machines stay up.
- [Scan](../results/scale/scan.json) records the SQL, both results and client wall times. The six visible groups exclude the synthetic marker group XX. The first request opened a customer engine, the second reused it. Local SSD and storage caches may already have held blocks.
- [Fork](../results/scale/fork.json) was run before marker delivery on the committed billion-row seed. A private VM added a row to a disk copy. A second VM opened a fresh copy from the same original version. Only disk copy and its readiness wait contribute to the displayed copy time. The animation shows [how virtax shares blocks](https://docs.virtax.dev/concepts/disks.md).
- [Reproduction and storage costs](../docs/scale.md) cover the test setup, including the two spot workers, three control machines and a separate load generator.

## Earlier experiments

- The burst uses [the separate 100-database run](../results/chaos-after-fixes.json). Worker arrivals and demand use the recorded trace. The departure animation uses a different time scale.
- The [gate failover test](../results/demo-power.json) lasted 23.6 seconds between successful writes. Clients retried. All 193,500 sent rows were present afterwards. This was an independent test and does not establish a general availability guarantee.
