"setup.py ROWS CPUS MEMORY ARCH: a writer with a table of ROWS rows, and forkdb.json"
import sys; from forkdb import *
rows, cpus, mem, arch = int(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4]
def find(kind, name):
    x = [l.split()[0] for l in vx(kind, "list").splitlines()[1:] if len(l.split()) > 1 and l.split()[1] == name]; return x[0] if x else None
net = find("network", "ch") or made("network", "create", "--name", "ch")
base = find("disk", "ch-image") or made("disk", "from-image", "docker.io/clickhouse/clickhouse-server:25.8", "--name", "ch-image", "--architecture", arch); vx("disk", "wait", base)
b = made("disk", "copy", base, "--name", "writer-boot"); d = made("disk", "create", "60G" if rows > 1e8 else "20G", "--name", "writer-data"); [vx("disk", "wait", x) for x in (b, d)]
t = time.time(); w = Machine(made("machine", "create", b, "--name", "writer", "--cpus", cpus, "--memory", mem, "--net", "eth0=" + net, "--block", f"data={d}:/var/lib/clickhouse", "--wait", "--", "sleep", "1000000000")); boot = ms(t)
D = os.path.dirname(os.path.abspath(__file__)); vx("machine", "fs", "write", w.id, "/etc/clickhouse-server/config.d/demo.xml", "--input", D + "/ch.xml"); vx("machine", "fs", "write", w.id, "/etc/clickhouse-server/users.d/demo.xml", "--input", D + "/users.xml")
t = time.time(); w.sh("chown -R root /var/lib/clickhouse /var/log/clickhouse-server; (setsid clickhouse-server --config-file=/etc/clickhouse-server/config.xml >/tmp/ch.log 2>&1 </dev/null &)"); w.ready(); cold = ms(t); print("machine", boot, "ms, clickhouse cold start", cold, "ms", flush=True)
w.q("CREATE TABLE events (org UInt32, ts DateTime, user UInt64, country LowCardinality(String), page LowCardinality(String), ms UInt32, amount Decimal(10,2)) ENGINE=MergeTree ORDER BY (org, ts)")
GEN = "INSERT INTO events SELECT number%50, toDateTime('2026-01-01')+intDiv(number,20), cityHash64(number)%2000000, ['DE','AT','CH','FR','US','GB'][1+cityHash64(number,1)%6], concat('/p/',toString(cityHash64(number,2)%300)), cityHash64(number,3)%3000, (cityHash64(number,4)%100000)/100 FROM numbers({}, {})"
t = time.time(); step = 25_000_000
for a in range(0, rows, step): w.q(GEN.format(a, min(step, rows - a)), max_insert_threads=max(1, int(cpus) // 2))
print("loaded", rows, "rows in", ms(t), "ms", w.q("SELECT formatReadableSize(sum(bytes_on_disk)), count() FROM system.parts WHERE active AND table='events'"), flush=True)
json.dump({"writer": w.id, "net": net, "rows": rows, "boot_ms": boot, "cold_ms": cold}, open("forkdb.json", "w"))
