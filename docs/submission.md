# Snoozehouse submission notes

The [submission form](https://virtax.dev/hackathon/submit/) asks for team and contact details, a public repository, an accessible video link and a short description of the project and its use of virtax. The demo URL is optional. The form has no separate proof-of-concept upload. The [rules](https://virtax.dev/hackathon/#rules) allow the judges to request a live demonstration.

Use the [narrated film](../film/out/master_16x9.mp4) for the video field. At 2:53 it fits the three-minute limit. Check playback signed out once a public URL exists. The [26-second replay](../film/out/proof.mp4) belongs alongside the source and raw trace in the README. Leave the optional demo field empty unless there is a usable public demo. Both recordings are offline and the disposable cluster has been removed.

## Suggested description

A customer sends one event at two in the morning. Why wake up a whole database?

Snoozehouse gives each customer a private ClickHouse database that sleeps between queries. A shared Rust gate confirms incoming events once they reach its disk log. The customer needs no running ClickHouse VM to accept a write.

The trick is deciding whose database a machine serves after ClickHouse is already warm. With virtax we capture an empty, running engine as a point and keep warm forks on spot workers. We can hand a query a spare fork, plug in a copy of the customer's committed disk, attach the encrypted table and replay pending rows. After 15 idle seconds we discard the VM and its writable copy. We also used the same primitives to try a private change on a billion-row database and throw it away.

At 0:56 the film follows a random number through a real cluster. Two different virtax VMs, two different disk copies, the same answer. The repository includes the capture script, event log and offline replay.

In a separate run, two spot workers served 1,000 private databases containing 5.05 billion synthetic rows. Three control VMs and a load generator supported the test. The gate acknowledged 1,000 new events in 1.39 seconds with zero customer engines opened. We then read them back in shuffled order, five queries at a time. Every customer got the right row count and their own marker exactly once.

## What to check in the film

| Time | Evidence |
| --- | --- |
| 0:37 | The virtax calls that make the design possible, implemented in [vm.py](../src/vm.py) |
| 0:56 | [Separate recording](../results/proof/cluster.ndjson) from the gate, SQL responses and virtax inventory |
| 1:30 | [1,000-database write and readback](../docs/scale.md) |
| 1:54 | [Identical SQL, two timings](../results/scale/scan.json) |
| 2:08 | [Autoscaler log](../results/proof/keeper.log) from the earlier burst test |
| 2:21 | [Power loss and recovery](../results/demo-power.json) |
| 2:34 | [Private test change](../results/scale/fork.json) and a clean original |

For a requested live walkthrough use [the small test](../README.md#follow-one-write). Keep the audience on the recorder output. A fresh marker and fresh IDs are expected. Setup and teardown stay off screen. Do not expose Terraform state, credentials or a public database endpoint.
