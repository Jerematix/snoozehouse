# Snoozehouse: ClickHouse that sleeps until you ask

Serverless ClickHouse on [virtax](https://virtax.dev), made for the virtax holiday hackathon. An idle database is only a disk; nothing of it runs. When a
question comes, a warm ClickHouse is forked in a virtual machine of its own, the disk is plugged in, and the answer is there, for most databases within
about a second. A hundred customers share a few cheap spot VMs, and each still has an own engine, key and disk.

[![The video, 2:26: a street at night, each house is a database](docs/poster.jpg)](film/out/master_16x9.mp4)

[Watch the video (2:26)](film/out/master_16x9.mp4)

| Recorded on 23 December 2026 | |
| - | - |
| 220 million rows, from asleep to answered | 2.22 s |
| 29 million rows grouped by country, once awake | 0.12 s |
| any of 100 databases, from asleep to first answer | 0.8 s (median), 4.4 s (slowest) |
| more workers for a burst | serving 59 to 77 s after they are asked for |
| the machine that takes in rows loses its power | 23.6 s until rows go in again, 193,500 sent, 193,500 there |

## What happens when a question comes

```mermaid
flowchart LR
  C[customer] -- rows and questions --> G[gate, Rust]
  G -- log on a regional disk --> L[(log)]
  G --> N[leading node]
  subgraph W[spot worker with virtax]
    N -- fork --> E[warm ClickHouse, own VM]
    D[(copy of the database's disk)] -- plug --> E
  end
  N -- answer --> C
  P[(virtax pool in a zonal bucket)] --- D
  K[keeper] -- starts and stops --> W
```

1. The leading node picks a worker and copies the database's disk there. A copy shares all data with the original, so its size hardly matters.
2. It takes a spare: a fork of a ClickHouse that is empty but warm. If none is left it forks one now. All forks share the memory of the parked original.
3. The disk is plugged into the running machine. `ATTACH TABLE` opens it with the customer's key, and rows that are still in the gate's log are added.
4. The question is answered. After 15 quiet seconds the machine and the copy are thrown away.

## What it does with virtax

- `machine capture` turns a started and warmed up ClickHouse into a **point**. Nobody waits for a boot again: starting ClickHouse alone took 5 s.
- `machine create --point … --on WORKER` **forks** it, one machine for each open database. One paused fork stays on every worker, so its memory is
  loaded once and shared by the others.
- `disk copy` gives every reader a view that cannot change under it, and every writer a **next version** to work on. The version counts once the gate has
  recorded it; a writer that dies before leaves the old one untouched.
- `machine plug … --mount` adds the disk to a machine that already **runs**. This is what lets one empty engine serve any database.
- `--egress eth0=none`: a customer's engine cannot open a connection to anywhere.
- The **pool** lies in a zonal bucket, with the worker's local SSD in front of it. Workers can therefore be spot VMs that vanish.
- Three **control** nodes. Every node follows whichever of them answers.

## The parts

- **Gate** (Rust, `ingester/`). The one address. Customers send rows and questions here with a token of their own. Rows of
  all databases go into one log and are acknowledged once they are on disk. A batch sent twice under one name counts once.
  It also keeps the catalog and says which worker leads.
- **Node** (`src/node.py`), on every worker. It keeps an empty, warm ClickHouse parked, whose memory all further ones share.
  One node leads: it plugs a copy of a database's disk into a spare engine, fetches the rows the gate still holds, and has
  the question answered. If it is gone, another one leads.
- **Fair share.** Who used the least processor time lately goes first, and nobody gets more than half of a worker that
  others want too. Questions that wait move to workers with room.
- **Keeper** (`src/keeper.py`), on three small VMs. It takes over the gate's disk when the gate is silent, and
  starts and stops spot workers by how many processors the questions ask for.
- **Folding.** Once enough rows wait, an engine writes them into the next version of the database's disk. A writer that dies
  before the version is recorded leaves everything as it was.

## Each customer apart

- An encryption key of its own (ClickHouse's encrypted disk, AES-128-CTR), a token of its own, a read-only database user,
  and a virtual machine per open database without any way out to the network.
- A place of its own in the bucket: `gs://…-customers/NAME/`, holding the parts of the newest version, encrypted. Only
  tokens limited to this one prefix write there. The rows leave the gate's log only once they are there.
- virtax itself keeps all disks mixed in one pool, in pieces of 4 MiB. That pool is the working copy.
- Tested: a token for customer A can neither read, write, delete nor list B's place (`src/try_bucket.py`). After deleting all
  disks of a database in the cluster, it came back from its place alone plus the gate's log with the same checksum over all rows: 27.1
  million rows in 6.9 s, 0.4 million in 2.2 s (`src/try_restore.py`).

One bucket with a prefix per customer has no practical limit on customers. A bucket per customer would also do: AWS allows 10,000 per
account and [up to a million on request](https://docs.aws.amazon.com/AmazonS3/latest/userguide/BucketRestrictions.html).

## Measured, 23 December 2026

100 databases, 987 million rows at the start, about 45,500 more per second throughout. Questions follow a real day of 100
Redshift Serverless instances ([Redset](https://github.com/amazon-science/redset)), 48 times faster than real; sizes of the
databases are made up. 90 % of the questions go to one database. Workers: 1 to 4 spot `n2-highmem-8`.

| Run | Questions | median | 95 % within | 99 % | slowest | failed |
| - | - | - | - | - | - | - |
| rush, 7 min, 2 workers growing to 4 | 1,236 | 0.06 s | 3.2 s | 10.1 s | 22.6 s | 0 |
| day in 30 min, two power losses, from 1 worker | 5,072 | 0.08 s | 45.7 s | 103 s | 172 s | 128 |
| the same after fixes, from 2 workers | 5,072 | 0.08 s | 32.1 s | 70.3 s | 118 s | 1 |

- In all three: no wrong answer, no acknowledged batch lost, doubled or torn (175,602 batches in the last run).
- The two days are not a clean before and after: the second had one more worker at the start, and its client asks again when nobody
  answers, with the clock running on. That is where most of the 127 refused questions went.
- The high percentiles come from a few minutes: a burst that meets two workers before new ones are up, and the two power losses.
  In most other minutes 95 % were answered within about 2 s.
- Gate's VM without power, in these runs: about 45 s until it answered again. Later the same day, behind a load balancer instead of
  an address that moves: rows were accepted again 23.6 s after the last one (`gcp/power.sh`), 193,500 rows sent, 193,500 there. About
  10 s of that are the gate reading its log. Clients must retry meanwhile.
- Leading worker without power: another one led after a few seconds.
- A new worker serves 59 to 77 s after it is asked for; about 20 s of that are the engines being parked.
- Any of the 100 databases from asleep to first answer, in turn: median 0.8 s, slowest 4.4 s before and 6.7 s after the day.

## What it costs

`src/costs.py`, an estimate from Google's list prices for europe-west1 without tax: a month with 100 databases, 1.1 billion rows, 45,500 new
rows a second around the clock and the questions of the day above at their real speed. Not a bill.

| | EUR a month |
| - | - |
| Snoozehouse: machines about 335, bucket requests and traffic about 400 to 670 | 750 to 1,000 |
| a small cluster for each customer, two copies and a keeper | about 12,800 |
| the same with a single machine each | about 5,600 |
| one cluster all customers share, two `n2-highmem-8` always on | about 800 |

- Against a cluster for each it is 13 to 17 times cheaper. Against one shared cluster it saves nothing at this rate of new rows; what it adds
  there is an own key, engine, disk and place for each customer.
- ClickHouse Cloud pauses services nobody asks. With rows coming in all the time they would have to stay on: 100 of the smallest come to about 14,700
  [USD a month](https://clickhouse.com/pricing.md) (Basic, europe-west4). That inserts keep them on is our conclusion, not in their docs.
- New rows are what costs: the bucket took in 38 GB in half an hour for rows that end up as less than 2. That is the first thing to improve.

## Found on the way

- virtax may ask a worker for a new disk that is dead, excluded or not, and the disk is then never ready. Databases start as a copy of an empty one instead.
- A disk that was taken from a living machine leaves a mount that leads nowhere. When it came back the gate read nothing from it. It now mounts anew,
  stops at read errors, and no takeover can format the disk.

## Not solved yet

- A burst waits about a minute for new workers. A spare worker would hide that and costs money all the time.
- The 30 minute day was not run again after the last fixes (load balancer, takeover, worker exclusion, template disk); each was tested by itself.
- Large questions run on one worker each. Spreading one over several worked in the first design, the new one does not do it.
- The way in is plain HTTP inside the network: no TLS, no public address.
- One table per database. Only Google Cloud was tried; neither AWS nor EBS was measured.
- A worker that loses power can take up to 2 GiB per disk with it that virtax had not put into the bucket yet. That is what the
  customers' places are for, but going back to them is a call by hand (`/restore`), not automatic.

## Run it

You need an existing Google Cloud project with billing, `gcloud` and Terraform. **This costs money**: the whole hackathon, all tests included, came
to roughly 9 EUR before tax (metered use times list prices, not the bill), but four workers left on would cost about 0.60 EUR an hour, and new rows add bucket traffic. Workers stop by themselves after 8 hours; the three
control VMs do not.

    cd terraform
    cp terraform.tfvars.example terraform.tfvars                          # then fill in project, your address, your public ssh key
    export GOOGLE_OAUTH_ACCESS_TOKEN=$(gcloud auth print-access-token)    # good for an hour
    terraform init
    terraform apply                      # everything; shows the plan and asks
    $(terraform output -raw watch)       # follow the setup on c0 until it says: Snoozehouse is ready
    terraform destroy                    # remove everything again, data included; asks first

That is all it takes. Terraform makes 38 resources: network and firewall, the internal load balancer, three buckets, the regional disk, two accounts with few
rights, eight VMs. It writes virtax's cluster file with virtax's own provider,
[`virtaxinstall`](https://docs.virtax.dev/setup/install/terraform.md), and lays it into a bucket with the programs. At its first start `c0` takes them from there,
installs virtax on all nodes, builds the gate, gives the log's disk its file system and makes the engines (`terraform/boot/`). It makes the keys itself, so none are in the
bucket or in Terraform's state. Which workers run and who holds the log's disk is not Terraform's business, since the keepers decide that. Port 22 is open to your
address only; all else stays inside the network. OpenTofu's registry does not have `virtaxinstall`; there it must be built from source.

What Terraform cannot do is in `gcp/`, as scripts:

    gcp/client.sh "python3 try.py"       # two customers, tokens, isolation
    gcp/client.sh "python3 load100.py"   # the hundred databases
    gcp/client.sh "python3 demo.py ask"  # the answers in the table above
    gcp/chaos.sh                         # a day in 30 minutes, with two power losses
    gcp/power.sh                         # rows go in while the gate's VM loses its power
    gcp/deploy.sh                        # after an apply with changed programs: put them on the nodes that run; also goes on with a setup that broke off
    gcp/stop.sh; gcp/start.sh            # stop paying for the machines, start them again

The measurements were made on a cluster that scripts with the same settings had set up; the Terraform version was written afterwards and has **not been applied to
Google Cloud yet**. What was tested: `terraform test` plans everything (no account needed), virtax's installer accepts the cluster file in a dry run, and the setup ran through
on five containers with Google, virtax and the engines faked, including a second run, a node that was off and a run that broke off.

## What is new

Everything here was made during the hackathon, from 22 to 24 December 2026: the gate, the node, the keeper, the Terraform and scripts, the tests and the film. Older are
only the tools that render and check the film (`film/tools/`, `film/lib/`), and third-party parts, listed in [NOTICE.md](NOTICE.md). ClickHouse and virtax are used as released.

## What is where

- `ingester/` the gate. `src/` node, keeper, engine and databases, tests, cost model. `terraform/` all of the cluster, from the network to the
  programs. `gcp/` scripts that ask, stop and break it.
- `results/` raw results of all runs. `film/` the video, [where its numbers come from](film/SOURCES.md) and what renders it.
- `old/` the first design and [what it measured](docs/first-design.md). "forkdb" in names and paths was the working title.

## License

[MIT](LICENSE) for the code. Usage data derived from Redset is for non-commercial use only; see [NOTICE.md](NOTICE.md).
