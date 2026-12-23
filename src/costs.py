"""costs.py: what a month costs, list prices without tax. EUR, Google europe-west1, read from Google's price list on 23 December 2026.
100 databases, 1.1 billion rows (18 GB), 45,500 new rows a second around the clock, 5,072 questions a day."""
H = 730; n2c, n2r, e2c, e2r = .031663, .004244, .021847, .002928; spot_c, spot_r, ssd_spot = .007093, .000948, .043524; pd, pd2 = .091055, .18211
vm = lambda c, r, cpu, gb: (c * cpu + r * gb) * H
LB = .0228 * H   # the internal load balancer's rule, 0.025 USD an hour, from memory
# ours
worker = vm(spot_c, spot_r, 8, 64) + 375 * ssd_spot
machines = 2 * worker + 120 / H * worker + 3 * vm(e2c, e2r, 1, 4) + 210 * pd + 20 * pd2 + LB   # two workers always, 120 extra worker hours for bursts (assumed), three e2-medium
# bucket: requests and bytes counted by Google during the 31 minutes of the last failure test. Rows came in at real speed, questions 48 times faster
half_hours = 30 * 48; A, B, C, D, IN, OUT = 1.028e-6, .182e-6, .569e-6, .018e-6, .0029138, .00054633
write = 21875 * A + 249014 * C + 38.3 * IN; read = 433826 * B + 324380 * D + 190.4 * OUT
low, high = write * half_hours + read * 30, (write + read) * half_hours   # reads belong to the questions (once a day) or to the rows (always): in between
store = 38 * .10016 + 18 * .018211 + 556 * half_hours * 5e-6
# others
small = 2 * vm(e2c, e2r, 2, 8) + vm(e2c, e2r, .5, 2) + 90 * pd; large = 2 * vm(e2c, e2r, 8, 32) + vm(e2c, e2r, .5, 2) + 230 * pd
own = 97 * small + 3 * large; shared = 2 * vm(n2c, n2r, 8, 64) + vm(e2c, e2r, .5, 2) + 230 * pd
cloud_usd = 100 * .20133 * H
p = lambda n, v: print(f"{n:78}{v:>10,.0f}")
p("ours: machines and their disks", machines); p("ours: bucket traffic, at least", low); p("ours: bucket traffic, at most", high); p("ours: storage", store)
p("OURS, at least", machines + low + store); p("OURS, at most", machines + high + store); p("ours with a tenth of the new rows, at most (assumes traffic falls alike)", machines + store + high / 10)
p("a cluster for each customer: 2 replicas + keeper; 97 of 2 vCPU/8 GB, 3 of 8/32", own); p("  the same with one machine each, nothing to take over", 97 * (vm(e2c, e2r, 2, 8) + 30 * pd) + 3 * (vm(e2c, e2r, 8, 32) + 100 * pd))
p("one cluster all share: 2 n2-highmem-8 + keeper, customers not apart", shared); p("ClickHouse Cloud Basic, smallest size, 100 services always awake, USD", cloud_usd)
print(f"own clusters / ours: {own / (machines + high + store):.0f} to {own / (machines + low + store):.0f} times")
