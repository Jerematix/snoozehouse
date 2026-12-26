# One thousand sleeping databases

Each customer has a token, a separate ClickHouse disk encryption key, a disk version and an archive prefix. The test creates a different dataset for each customer. A thousand copies of the same initial customer would make the storage workload look artificially cheap.

| Databases | Synthetic events per database | Total events |
| ---: | ---: | ---: |
| 1 | 1,000,000,000 | 1,000,000,000 |
| 9 | 100,000,000 | 900,000,000 |
| 90 | 20,000,000 | 1,800,000,000 |
| 900 | 1,500,000 | 1,350,000,000 |
| 1,000 | | 5,050,000,000 |

The initial load uses privileged SQL inside the guests. ClickHouse generates the rows in batches from deterministic, customer-specific inputs. We stop merges on the loader, ask for large parts and archive each part once. The seed exercises disk writes and recovery storage. Only the subsequent 1,000 probe events exercise normal customer ingest. This experiment measures how many databases the pool can hold and open in turn. It makes no claim about serving 1,000 simultaneous scans.

## What we measured

The committed seed contains 111,945,095,957 bytes (104.26 GiB) in 1,825 active ClickHouse parts. That is the sum of `system.parts.bytes_on_disk` in the loaders. The largest database accounts for 19,466,739,302 bytes in 250 parts. The separate archive added 1,825 part uploads and 1,000 manifests.

The client sent five requests at a time. It took 1.387 s to acknowledge all 1,000 individual probes, including client checkpointing. The leader, epoch and two workers stayed in place. The number of customer engines and active folds was zero at both snapshots. The completed open and fold counters did not move. In shuffled order the client then queried each customer through its own token. All 1,000 responses had the right total, exactly one probe, the expected customer number and one row fetched from the gate. Median and nearest-rank p95 of client wall time were 1.698 s and 3.351 s. The slowest request, `s0121`, took 16.681 s including a retry after the VM startup wait timed out.

The final [SQL scan](../results/scale/scan.json) ran twice on the same worker. The first call spent 6.467 s opening the engine, 0.025 s fetching one log row and 36.026 s executing the query. The total measured by the client was 42.535 s. The repeat took 7.631 s with the same results. Only the customer engine was cold. The worker and storage caches were reused. The separate [fork experiment](../results/scale/fork.json) used a different worker and a version without a probe. Its timings cannot be added to the scan's.

## What a fork shares

1. **Compute.** A virtax point captures an empty, running ClickHouse. Forking the VM gives the new engine its own execution state. The point has no customer data attached.
2. **Data.** The writer detaches the table, syncs the filesystem and unplugs its disk before publishing a version in the gate. Readers use [`vx disk copy`](https://docs.virtax.dev/concepts/disks.md) on that committed version. Both disks reference the existing blocks. Each gets its own writable layer. Reading uncached blocks, writing metadata, replaying events and merging parts can all cost I/O.
3. **Freshness.** The worker plugs the copy into the VM, attaches the encrypted table, checks its row count and fetches batches newer than the version's log position. Normal queries are read-only. The deliberate extra write in the film uses a privileged test VM on a discarded copy, before any probe events arrive.
4. **Recovery.** The [virtax pool](https://docs.virtax.dev/internals/bucket-pool.md) is in a zonal Google Cloud Rapid bucket. A second, regional Standard bucket holds encrypted ClickHouse parts and a manifest for each customer. No archive is restored or duplicated to open a reader. The additional copy for recovery still costs storage and writes.

The film demonstrates a disposable branch from one committed version. It tests that the private row is absent from a second view, and that the catalog still references the original version. Disk-copy time includes the CLI call and its readiness wait. VM fork, attach, first read and replay have separate costs. The sharing mechanism comes from virtax's disk implementation. Row counts alone cannot prove how many bytes the storage engine moved.

An arbitrary S3 prefix has no such disk abstraction. For a file-based equivalent, reference immutable objects from a versioned manifest. Start a branch with the same manifest, write new objects under separate keys and publish a new manifest atomically. Keep every object referenced by a live branch, including during merges and retention cleanup. A durable branch would also need its own log position, permissions and lifecycle. The archive here keeps only the latest recovery version and cannot safely serve that role as-is.

## Reproduce the test

Use a fresh, disposable Google Cloud project in the [Terraform setup](../README.md#run-it). Set `workers = 2` and note a UTC timestamp **before** applying. The two workers are spot `n2-highmem-8` machines. Three `e2-medium` control machines run virtax, the gate and keepers. One `e2-standard-4` client drives the test. The internal load balancer, disks and buckets also incur charges. Use a project with Cloud Monitoring available. The local operator needs permission to read time series.

From the repository root, after setup reports ready, run

```sh
python3 src/scale.py plan
gcp/client.sh 'python3 scale.py pilot'
python3 src/bucket_cost.py --project "$PROJECT" --start "$START" --save pilot-counters.json
```

The pilot includes 10 databases, 132 million rows and three size classes. Wait for delayed Monitoring metrics and inspect them before continuing. In this run the archive reported 48 writes, comprising 38 parts and 10 manifests. Check that the received bytes reflect the full pilot. In a separate terminal, keep the watcher running during the rest of the test

```sh
gcp/watch-cost.sh "$START" 2.50
```

At the threshold in US dollars the watcher sets `scale-run/STOP` on the test client. This stops scheduling new batch jobs. It cannot cancel jobs already sent, prevent background I/O, stop VMs or guarantee a final bill. Counters lag by several minutes. Check the watcher for errors and supervise the run. The generator also bounds job concurrency, scheduling time, total active part bytes and part count. The client checkpoints completed databases and reuses committed versions on retry.

```sh
gcp/client.sh 'python3 scale.py fill --jobs 8'
gcp/fork.sh w0 > fork.json
gcp/client.sh 'python3 scale.py verify --jobs 5'
# Allow at least 16 quiet seconds before the cold query.
gcp/client.sh 'python3 scale.py scan'
```

The test client holds credentials. Retrieve **only** `loaded.json`, `sent.json`, `ingest.json`, `verified.json` and `scan.json` from its `scale-run/` directory and put them with `fork.json` in a new results directory. To reproduce the film with those reports, use [the film instructions](../film/README.md). Never copy the whole client directory or commit Terraform state.

Stop the watcher and run `terraform -chdir=terraform destroy` for the disposable test deployment as soon as the measurements are saved. Stopping VMs alone leaves storage and other billable resources. Wait for the final counters, then run the cost tool again while the project still exists. Always check actual billing separately.

## What this run cost

Our estimate for this one experiment is **roughly €1.50 before tax**. This includes the pilot, loading the rest of the databases, the fork, marker reads and two scans. The billing export is authoritative. The estimate excludes speech synthesis, the earlier experiments and the cost of the local render.

| Observed or estimated component | Estimate |
| --- | ---: |
| [All observed storage requests](../results/scale/storage.json), including the working pool | $0.69 |
| Rapid transfer, 112.6 GiB in and 106.8 GiB out | $0.42 |
| Total requests and Rapid I/O, calculated before rounding | **$1.12** |
| [Six VM lifetimes](../results/scale/uptime.json), including the workers' local SSDs | €0.39 |
| Persistent disks, provisioned for about 50 minutes | €0.02 |
| [Public VM addresses](https://cloud.google.com/vpc/network-pricing) and [forwarding rule](https://cloud.google.com/load-balancing/pricing) | about $0.04 |

The €1.50 figure uses the approximate €0.91 per USD implicit in the earlier [Google list prices](../src/costs.py), plus a few cents of allowance for stored byte-hours and minor traffic. It is an order-of-magnitude estimate. The two workers used the earlier spot rates. The three control machines each account for one full CPU equivalent and 4 GiB, and the client for four CPUs and 16 GiB. VM rates can change. Google Monitoring has minute-scale resolution and a reporting delay.

Google Monitoring counted 1,409,196 API requests across all three buckets, including free deletions. The 2,825 Standard archive writes alone cost about **$0.014**. Pricing every observed operation at class A, even the free ones, would put requests plus Rapid transfer at $2.04. Most of the request spend came from Rapid operations on the working disks. The [pilot snapshot](../results/scale/pilot-counters.json) was about $0.039 including setup and is already included in the later totals. Our watcher used a $2.50 threshold for requests and Rapid transfer. Terraform removed all 36 resources after the run. The project was empty of compute instances, disks, forwarding rules and buckets. We requested project deletion and confirmed billing was disabled.

## How to read the storage bill

The demo uses [Google Cloud Storage](https://cloud.google.com/storage/pricing) in Belgium. The disk pool uses [Rapid storage](https://docs.virtax.dev/setup/google-zonal-pool.md). The archive and setup buckets use regional Standard storage. The rates below are USD list-price inputs for the demo. Check the actual region, SKU and billing export for a definitive amount.

| Operation | USD per 1,000 |
| --- | ---: |
| Standard write or list | 0.005 |
| Standard read | 0.0004 |
| Rapid create or open for writing | 0.00113 |
| Rapid open for reading | 0.0002 |
| Rapid write to an open object | 0.000625 |
| Rapid read from an open object | 0.00002 |

Rapid adds $0.0032 per GiB written and $0.0006 per GiB read. The estimate uses Monitoring's request and byte counters. It maps the bidirectional RPCs with an `.Open` suffix to open operations and the others to reads and writes on open objects. It also shows a sensitivity check that prices every counted request at the class A rate for its bucket. Both figures exclude stored byte-hours, machines, disks, load balancing, external network traffic, taxes and any missing metrics. The second figure only covers observed counters, so it cannot cap the bill.

For comparison, the [AWS S3 Standard example](https://aws.amazon.com/datasync/pricing/) prices PUTs at $0.005 per thousand. At that rate a PUT per seed event would cost $25,250 in requests alone. The Standard archive uses one object per ClickHouse part and one manifest per database. The virtax working pool generates separate requests, including metadata and small writes. Never estimate the entire workload from the archive PUT count alone. No AWS resources were used in this experiment.

Recalculate offline with

```sh
python3 src/bucket_cost.py --file results/scale/pilot-counters.json
python3 src/bucket_cost.py --file results/scale/storage.json
```

## Hosting economics

Rapid transfer is metered on physical bytes. At [Google's listed rates](https://cloud.google.com/storage/pricing), writing 1 TiB costs $3.2768 and reading 1 TiB costs $0.6144. These transfer fees are separate from operations and storage. For the [large run](../results/scale/storage.json), the $0.42442 of transfer was smaller than the $0.69249 of operations. The 916,698 writes to open Rapid objects alone account for about $0.573.

Request size can change the conclusion. For 1 TiB written to already open objects, 1 MiB per billable Class C operation would cost $0.66 in write operations. At 4 KiB per operation the same volume would cost $167.77 in operations. These are sensitivity examples. A logical SQL insert, a ClickHouse part, a virtax disk block and a billable RPC are different units. Batching, background merges and the archive all affect the bill.

The [older 100-customer model](../src/costs.py) estimates €745–1,011 per month at 45,500 incoming rows per second, versus about €800 for a shared cluster. This is a rough infrastructure comparison. The assumed workload, retention and isolation differ from commercial offerings. The 1,000-database test used a bulk seed with merges stopped during loading and only one live probe per tenant. Extrapolating its per-tenant cost to a busy service would understate ongoing writes.

Budget separately for [virtax licensing](https://virtax.dev/pricing/). At the published starting rate of $25 per worker vCPU per month, 16 continuously licensed worker vCPUs would add $400 per month before any discounts or extra workers. Check commercial eligibility, terms and the operator's contract before using that assumption. The model also leaves out support and on-call costs.

Our first pilot would be isolated databases with sporadic analytical queries and enough tolerance for the first read. Keep hot tenants on a shared or dedicated always-on service when they need predictable latency. Before offering an SLA, measure physical bytes per retained byte and operations by class over a full merge and retention cycle. Include idle capacity, bursts, worker replacement time, automatic archive restore, gate failover and tenant isolation tests. This prototype still requires manual archive recovery.
