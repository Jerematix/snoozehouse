# What the film shows

The houses, trucks, disks and data blocks are illustrations. The movie compresses time. Its opening map has 20 streets of 50 houses, one per database. A gold door records an acknowledged event. Green marks a completed check. The lights accumulate so viewers can see the final score.

## One marker through two machines

The [raw stream](../results/proof/cluster.ndjson) comes from [gcp/record.sh](../gcp/record.sh) on a fresh two-worker Terraform deployment. It contains selected fields from the gate, ClickHouse replies and `vx machine list --json` and `vx disk list --json`. A separate [recorder](../demo/record.py) samples inventory after the responses. Each timestamp is elapsed time at observation, so retirement may have happened slightly earlier. The two VM IDs belong to one worker. This tests query lifecycle and replay, independent of host failure.

The main film at 0:56 shortens IDs, labels the observations and adjusts playback to the narration. Timestamps on the left retain the original elapsed times, rounded to hundredths of a second. The [silent replay](out/proof.mp4) shows the events at 1× with millisecond timestamps and holds the last frame for reading. Both are rendered from the captured data. No dashboard or terminal screenshots are simulated. The offline checks verify the data in the recording. A new deployment is needed for an independent live run.

The [separate bucket counters](../results/proof/storage.json) include setup and teardown for this small run. Across all three buckets, Google Monitoring counted 30,222 operations including free deletions. Using the [same estimator](../src/bucket_cost.py), observed operations cost about $0.010 and Rapid transfer $0.014. This $0.024 estimate excludes compute, storage time, other networking and taxes. The large run below has its own counters. Terraform removed all 36 resources, and project deletion and disabled billing were confirmed.

## The 1,000-database test

- [Seed](../results/scale/loaded.json) records the row count, active part bytes, part count and elapsed time per database. These are synthetic data. The sum of active part bytes excludes the separate archive, the filesystem and other overhead.
- [Delivery](../results/scale/sent.json) and [readback](../results/scale/verified.json) provide the order in which the client recorded completed requests. Requests overlap. Their spacing on screen is illustrative. Each read checks the total, marker count and customer-specific marker value. The [worker counters](../results/scale/ingest.json) cover the marker phase only. Parked, empty engines and control machines stay up.
- [Scan](../results/scale/scan.json) records the SQL, both results and client wall times. The film shows the actual SQL and breaks out opening, replay and query time. Both results include the synthetic marker group XX. The first request opened a customer engine, the second reused it. Local SSD and storage caches may already have held blocks.
- [Fork](../results/scale/fork.json) was run before marker delivery on the committed billion-row seed. The migration example uses a privileged VM that adds one row to a private disk copy. A second VM opened a fresh copy from the same original version and found zero extra rows. The customer SQL endpoint remains read-only.
- [Reproduction and storage costs](../docs/scale.md) cover the test setup, including the two spot workers, three control machines and a separate load generator.

## Earlier experiments

- The burst uses [the separate 100-database run](../results/chaos-after-fixes.json). The four lines on screen come from a [keeper log excerpt](../results/proof/keeper.log) for the same run. Demand and worker arrivals use the recorded trace. Playback is compressed.
- The [gate failover test](../results/demo-power.json) lasted 23.6 seconds between successful writes. Clients retried. All 193,500 sent rows were present afterwards. This was an independent test and does not establish a general availability guarantee.
