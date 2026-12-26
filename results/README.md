# Snoozehouse evidence

[Main film · 2:53](../film/out/master_16x9.mp4) · [Cluster replay · 26 s](../film/out/proof.mp4) · [Captions](../film/out/captions.srt) · [Implementation](../src/vm.py) · [License and credits](../NOTICE.md)

## Follow one number

Start with the [14 events](proof/cluster.ndjson) from a two-worker virtax 0.1.19 cluster on Google Cloud. The [recorder](../demo/record.py) sent one random marker while the database was asleep. It observed the disk and machine lists before and after each query. The two responses give the total row count, number of matching markers and value.

| Elapsed | Observation |
| --- | --- |
| 3.013 s | The gate acknowledged marker **300012**. At 3.023 s, zero customer copies were attached. |
| 3.532 s | ClickHouse returned **1500001 · 1 · 300012**. The next inventory showed VM `mch_b3343020…` and disk `dsk_60ca14b5…`. |
| 19.585 s | The observer saw that the first VM and its disk copy were gone. The application retired them after the idle timeout. |
| 20.097 s | Identical SQL returned **1500001 · 1 · 300012**. The next inventory showed VM `mch_4c87f9aa…` and disk `dsk_fd9e268f…`. |

Both VMs ran on worker `w1`. The committed version stayed the same. The silent video plays these observations at their recorded offsets and holds the last frame for reading. The narrated film adjusts pacing and abbreviates IDs. [Film sources](../film/SOURCES.md) explain the illustrations and separate runs.

## Check the records offline

Run from the repository root with Python 3.10+ and its standard library. The commands make no cloud requests.

```sh
python3 demo/replay.py --check
python3 demo/replay.py
python3 -m unittest discover -s tests
python3 src/bucket_cost.py --file results/scale/storage.json
python3 src/bucket_cost.py --file results/proof/storage.json
```

These checks compare saved results with one another and with the inputs to both videos. For an independent run with a fresh marker, see [Follow one write](../README.md#follow-one-write). Provisioning the [Terraform deployment](../terraform) incurs charges. There is no permanent test endpoint.

## Where the numbers come from

| Film | Test | Records and limits |
| --- | --- | --- |
| 0:37 | Warm ClickHouse engine | [Capture, fork and plug](../src/vm.py), [placement and replay](../src/node.py), [gate](../ingester/src/gate.rs) |
| 0:56 | One database, two VMs | [Trace with full IDs](proof/cluster.ndjson), [recorder entry point](../gcp/record.sh), [storage counters for this run](proof/storage.json) |
| 1:30 | 1,000 databases | [5.05 billion synthetic rows](scale/loaded.json), [1,000 writes](scale/sent.json), [engine counters](scale/ingest.json), [1,000 verified replies](scale/verified.json). The bulk seed was generated in ClickHouse. Readback used five concurrent queries. |
| 1:54 | Billion-row scan | [SQL, both answers and phase timings](scale/scan.json). Same worker and same result. First call 42.53 s, repeat 7.63 s. |
| 2:08 | Burst in the earlier 100-database test | [Keeper excerpt](proof/keeper.log), [worker and controller observations](operations.log), [full run](chaos-after-fixes.json). The two extra workers served after 58.7 s and 64.0 s. |
| 2:21 | Separate gate power cut | [Timestamped attempts and final counts](demo-power.json). The longest gap between successful writes was 23.584 s. All 387 batches of 500 rows were present after retries. |
| 2:34 | Private disk copy | [Original and private row counts](scale/fork.json). The privileged fork got one test row. A fresh copy of the original had none. The 18 ms disk copy excludes attach and query time. |

## Other measurements

- [Earlier customer queries](demo-ask.json) and [recovery after disk removal](demo-restore.json) include SQL replies and the before and after checksum.
- The [seven-minute burst](rush-autoscale.json) and [fault runs before](chaos-before-fixes.json) and [after fixes](chaos-after-fixes.json) keep errors and retries. The latter completed 5,071 of 5,072 queries. One timed out. The [operations excerpt](operations.log) contains selected lifecycle messages across the surrounding journal window, sorted by logged time. Each line identifies the reporting node. Hostnames, process IDs, stack traces and network details are omitted.
- [Pilot](scale/pilot-counters.json), [storage](scale/storage.json) and [VM uptime](scale/uptime.json) support the [cost estimate](../docs/scale.md#what-this-run-cost). The estimates use Monitoring counters. The billing export determines actual charges.
- [Earlier design](../docs/first-design.md) covers the [Mac run](mac.json), [Google Cloud scan](gcp-scan.json), [calm](calm-1-worker.json), [one-worker rush](rush-1-worker.json), [three-worker rush](rush-3-workers.json), [day](day-1-worker.json) and [after-loss](after-loss-1-worker.json) experiments.
- [Render verification](../film/out/verify.json) covers the video export. [Checksums](SHA256SUMS) cover the measurements, videos, captions and render report. Run `shasum -a 256 -c results/SHA256SUMS` from the repository root to verify a download.

The [MIT license](../LICENSE) covers our code. [Third-party terms](../NOTICE.md) apply to the older Redset-derived workload, fonts and other assets.
