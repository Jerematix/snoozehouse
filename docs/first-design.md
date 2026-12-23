# Measured with the first design

Three Google Cloud spot VMs `n2-highmem-8` (8 vCPU, 64 GB, one 375 GB local SSD), europe-west1-b, pool in a zonal bucket,
virtax 0.1.19, ClickHouse 25.8. The workers are VMs themselves, so every machine is a VM in a VM.

| What | Result |
| - | - |
| From nothing to an open database, 60 forks, small table | median 0.54 s, slowest 0.62 s, all answers right |
| Cold start of ClickHouse, for comparison | 5.1 to 5.2 s, without booting its machine |
| Loss through the VM in a VM, CPU only | about 25 to 45 % |

600 million rows (10.3 GB), pinned to every worker, median of 3 rounds, all answers equal:

| Query | 1 worker, first / again | 2 workers | 3 workers |
| - | - | - | - |
| three sums over everything | 10.1 / 2.5 s | 6.2 / 1.6 s | 4.9 / 1.0 s |
| group by country and page | 13.5 / 6.9 s | 7.8 / 3.7 s | 6.0 / 2.5 s |
| top 10 of 2 million users | 21.1 / 12.8 s | 12.3 / 7.0 s | 9.5 / 5.2 s |

"First" is right after the fork. Getting ready comes on top: about 0.55 s for one worker, 1.45 s for two or three.

Steady ingestion for 180 s, a flush every 30 s, one writer killed at work: 171,840 rows sent, 171,840 in the database,
21 of 21 queries saw every row acknowledged before them. An insert was acknowledged in 3.1 ms (median), a fresh query
took 0.58 s in all. Successful writers were awake for 5.0 s of the 180 s; the killed attempt is not counted.

## A hundred databases, first design

23 December 2026. 100 databases, 987 million rows at the start: 3 with 200 million, 12 with 25, 25 with 3, 60 with 0.2. Sizes
are made up but follow what is published: most databases are small, few are large. Questions follow a real day of 100
Redshift Serverless instances ([Redset](https://github.com/amazon-science/redset)): 5,074 from 10 of them, 90 % from one.
Only arrival times and how much each question reads (as one of three kinds) are taken over. 45,500 rows/s come in for all
100 the whole time. Router and engines ran on the workers, the ingester on a 2 vCPU VM, the clients on w2.

| Run | Questions | median | 95 % within | 99 % | CPU of worker(s) |
| - | - | - | - | - | - |
| whole day in 30 min, 1 worker, ingester killed twice | 5,072 | 0.08 s | 7.2 s | 41.5 s | 54 % |
| rush, 48 times faster than real, 1 worker | 852 | 1.3 s | 46.2 s | 73.0 s | 85 % |
| the same rush, 3 workers | 857 | 0.04 s | 1.9 s | 8.6 s | w0: 25 % |
| two busy hours, 8 times faster, 1 worker | 458 | 0.06 s | 3.2 s | 12.2 s | 40 % |
| after losing the worker and its local disk, 1 worker | 96 | 0.30 s | 3.5 s | 4.8 s | 39 % |

- Asleep to first answer (`count()`), all 100 in turn: median 0.57 to 0.65 s, slowest 2.1 to 2.7 s; 0.95 and 3.9 s with an empty cache.
- No answer missed an acknowledged row. Two were flagged in the first run by a check that was too strict (two subqueries
  of one question, rows arriving between them); it was corrected. Seven questions failed, two through a race with folding
  and five under overload in the one-worker rush. The race and one overload error are fixed, the latter not yet run under overload again; "no room" stays possible.
- After all runs 1,161,302,500 rows are there: the start, every acknowledged insert, and one of 100 rows that was written but
  not answered when the ingester was killed. No acknowledged batch lost, doubled or torn.
- The ingester used 0.15 cores and up to 1.9 GB of memory, an insert took 4 ms (median). After a kill it was back in
  4 to 6 s; clients must retry meanwhile (905 inserts got no answer).
- The worker was stopped with its local disk discarded: 67 s from stopped to back in the cluster, 14 s more for the engines.
- The one-worker rush also carried more folding than the three-worker one (21 against 16 million rows).

Bucket against network disk, measured on n2-highmem-8: bucket about 1.85 GB/s with 6 processes, a 500 GB pd-ssd 0.49 GB/s
at 0.24 ms per read. Attaching a Google disk to a VM took 2.2 to 2.5 s, plugging a virtax disk 8 ms. Hence data in the
bucket, local NVMe as cache, one network disk for the log. EBS itself was not measured.

The programs of this design are in `../old/`, the raw results in `../results/`.
