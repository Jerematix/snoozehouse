"""forkdb, second design: one warm, empty ClickHouse is the engine; a database is only a disk.

The engine is captured once as a point. On every worker one fork of it is parked, so its memory is there already and
every further fork shares it. To answer a query: fork the engine, plug a copy of the database's disk, attach its tables.
To write: the same with the disk itself, then a copy of the disk is the new version. An idle database costs its bytes."""
import sys, uuid; from forkdb import *
HERE = os.path.dirname(os.path.abspath(__file__)); WORKERS = os.environ.get("WORKERS", "w0 w1 w2").split()
STATE = lambda kind: os.path.expanduser("~/engine.json" if kind == "L" else f"~/engine-{kind}.json")  # L: 8 cpus and 24 GiB, S: 4 and 6
SLOTS, seat = 16, lambda slot, i: f"10.64.0.{100 + slot * 8 + i}"
FREE, GATE = list(range(SLOTS)), threading.Condition()
def copy(disk, name, wait=60):
    "a copy of a disk; a worker that has just let go of it needs a moment to say so"
    end = time.time() + wait
    while True:
        try: c = made("disk", "copy", disk, "--name", name); vx("disk", "wait", c); return c
        except RuntimeError as e:
            if '"conflict"' not in str(e) or time.time() > end: raise
            time.sleep(.02)
class Engine:
    def __init__(s, kind="L"): s.kind = kind; s.f = json.load(open(STATE(kind))); s.net, s.point, s.boot = s.f["net"], s.f["point"], s.f["boot"]
    @staticmethod
    def build(net, image, cpus, mem, kind="L"):
        b = made("disk", "copy", image, "--name", "engine-boot"); vx("disk", "wait", b)
        m = Machine(made("machine", "create", b, "--name", "engine", "--cpus", cpus, "--memory", mem, "--net", "eth0=" + net, "--wait", "--", "sleep", "1000000000"))
        for a, z in (("ch.xml", "config.d"), ("users.xml", "users.d")): vx("machine", "fs", "write", m.id, f"/etc/clickhouse-server/{z}/demo.xml", "--input", f"{HERE}/{a}")
        c = "".join(f"<t{x}x{k}><shard>" + "".join(f"<replica><host>{seat(x, i)}</host><port>9000</port></replica>" for i in range(k)) + f"</shard></t{x}x{k}>" for x in range(SLOTS) for k in range(2, 9))
        vx("machine", "fs", "write", m.id, "/etc/clickhouse-server/config.d/teams.xml", inp=f"<clickhouse><remote_servers>{c}</remote_servers></clickhouse>")
        t = time.time(); m.sh("mkdir -p /data; chattr +i /data; lsattr -d /data | grep -q i; chown -R root /var/lib/clickhouse /var/log/clickhouse-server; (setsid clickhouse-server --config-file=/etc/clickhouse-server/config.xml >/tmp/ch.log 2>&1 </dev/null &)"); m.ready(); cold = ms(t)
        m.q("SELECT uniqExact(number%1000), quantile(number) FROM numbers_mt(1000000) GROUP BY number%7 FORMAT Null"); [m.q(x) for x in TIDY]; m.sh("sync; echo 3 > /proc/sys/vm/drop_caches"); time.sleep(5)
        p = made("machine", "capture", m.id, "--name", "engine"); vx("point", "wait", p); m.drop()
        json.dump({"net": net, "point": p, "boot": json.loads(vx("point", "get", p, "--json"))["disks"][0]["disk"], "cold_ms": cold, "cpus": int(cpus)}, open(STATE(kind), "w")); return cold
    def fork(s, on=None, name="q", ip=None, alone=False):
        t = time.time(); b = made("disk", "copy", s.boot, "--name", name)
        m = Machine(made("machine", "create", b, "--point", s.point, "--name", name, "--net", "eth0=" + s.net + (":" + ip if ip else ""), *(["--on", on] if on else []), *(["--egress", "eth0=none"] if alone else []))); m.ip = ip
        s.until(m, "running", 10); m.fork_ms = ms(t); return m
    def until(s, m, phase, wait):
        "a machine that does not come up is dropped, never waited for without end"
        try: vx("machine", "wait", m.id, phase, timeout=wait)
        except BaseException: threading.Thread(target=m.drop).start(); raise
    def park(s):
        "keep the engine's memory on every worker"
        def one(w): m = s.fork(w, "parked-" + s.kind); m.ready(); t = m.fork_ms; vx("machine", "pause", m.id); return w, t
        with cf.ThreadPoolExecutor(len(WORKERS)) as ex: return dict(ex.map(one, WORKERS))
    def open(s, disk, tables, on=None, name="q", ip=None):
        "an engine with a database's disk plugged in and its tables attached"
        t = time.time(); m = s.fork(on, name, ip)
        try: s.plug(m, disk, tables, t); return m
        except BaseException: threading.Thread(target=m.drop).start(); raise
    def plug(s, m, disk, tables, t):
        t1 = time.time(); vx("machine", "plug", m.id, "block", "data", disk, "--mount", "/data"); p = ms(t1); t1 = time.time()
        # plug answers before the disk is mounted inside: attaching then would find an empty directory. Waited for while the server comes up
        with cf.ThreadPoolExecutor(1) as ex: mounted = ex.submit(m.sh, "for i in $(seq 2000); do mountpoint -q /data && exit 0; sleep .005; done; exit 1"); m.ready(); mounted.result()
        r = ms(t1); t1 = time.time(); [m.q(x) for x in tables]; m.steps = {"fork_ms": m.fork_ms, "plug_ms": p, "server_and_mount_ms": r, "attach_ms": ms(t1), "total_ms": ms(t)}
ROWS = "SELECT sum(rows) FROM system.parts WHERE active AND database='default'"
class Database:
    "a name, a disk, its newest version and how to attach its tables; nothing of it runs"
    def __init__(s, e, name, load=True):
        s.lock = threading.RLock(); s.e, s.name, s.path = e, name, os.path.expanduser(f"~/db-{name}.json"); s.d = json.load(open(s.path)) if load and os.path.exists(s.path) else {"disk": None, "version": None, "tables": []}
    def save(s):
        "in one step: the version, its rows and the last buffer file in it belong together"
        with open(s.path + ".new", "w") as f: json.dump(s.d, f); f.flush(); os.fsync(f.fileno())
        os.replace(s.path + ".new", s.path)
    def create(s, size, tables):
        s.d["disk"] = made("disk", "create", size, "--name", s.name); vx("disk", "wait", s.d["disk"])
        s.d["tables"] = [f"ATTACH TABLE {n} UUID '{uuid.uuid4()}' ({c}) ENGINE=MergeTree ORDER BY ({o}) SETTINGS disk=disk(type='local', path='/data/')" for n, c, o in tables]; s.names = [n for n, _, _ in tables]; s.save()
    def check(s, m, d):
        "every opening holds exactly the rows its version was put away with, or it is not used"
        n = m.q(ROWS)
        if n != d.get("rows", "0"): m.drop(); raise RuntimeError(f"{s.name}: opened with {n} rows, its version has {d.get('rows')}")
    def write(s, work, on=None, upto=None, before=lambda: None, opened=None, gone=lambda m: m.drop()):
        """wake a fork of the newest version, run WORK(machine), put its disk away as the next version, sleep.
        Until the last step nothing points at it: a writer that dies leaves the old version and the buffer as they were."""
        t = time.time(); d0 = s.d; d = copy(d0["version"] or d0["disk"], s.name + "-next"); m = opened(d, d0["tables"]) if opened else s.e.open(d, d0["tables"], on, s.name + "-writer"); T = {}
        def job():
            t1 = time.time(); s.check(m, d0); work(m); T["work_ms"] = ms(t1); t1 = time.time(); T["rows"] = m.q(ROWS)
            for x in d0["tables"]: m.q("DETACH TABLE " + x.split()[2] + " SYNC")
            m.sh("sync"); vx("machine", "unplug", m.id, "data"); T["put_away_ms"] = ms(t1)
        ex = cf.ThreadPoolExecutor(1); f = ex.submit(job); ex.shutdown(wait=False)
        def tidy(*disks): gone(m); [vx("disk", "remove", x, check=False) for x in disks if x]
        try:
            while not cf.wait([f], timeout=.5).done:
                if json.loads(vx("machine", "get", m.id, "--json"))["phase"] != "running": raise RuntimeError(f"{s.name}: its writer died")
            f.result(); t1 = time.time(); v = copy(d, s.name + "-version")
        except BaseException: threading.Thread(target=tidy, args=(d,)).start(); raise
        with s.lock: before(); s.d = d0 | {"version": v, "rows": T.pop("rows")} | ({"upto": upto() if callable(upto) else upto} if upto else {}); s.save()
        T["version_ms"] = ms(t1); threading.Thread(target=tidy, args=(d, d0["version"])).start()
        return m.steps | T | {"awake_ms": ms(t)}
    def reader(s, on=None, ip=None, also=lambda: None):
        "a fork of the newest version; ALSO runs at the same instant, to take down what that version does not hold yet"
        t = time.time()
        with s.lock: d = s.d; m_also = also(); c = copy(d["version"] or d["disk"], s.name + "-q")
        x = ms(t); m = s.e.open(c, d["tables"], on, s.name + "-q", ip); m.also = m_also; m.steps = {"copy_ms": x} | m.steps; s.check(m, d); return m
    def team(s, k): return Team(s, k)
class Team:
    """K forks of one version on K workers. They are the same bytes, which is what ClickHouse's parallel replicas need, and
    sit at addresses the engine knew as a cluster before it was captured: any plain SELECT is shared out between them."""
    def __init__(s, db, k):
        t = time.time()
        with GATE:
            while not FREE: GATE.wait()
            s.slot = FREE.pop(0)
        s.m = []
        try:
            with cf.ThreadPoolExecutor(k) as ex:
                for f in [ex.submit(db.reader, WORKERS[(s.slot + i) % len(WORKERS)], seat(s.slot, i) if k > 1 else None) for i in range(k)]: s.m.append(f.result())
        except BaseException: s.drop(); raise
        s.set = {} if k == 1 else dict(enable_parallel_replicas=2, parallel_replicas_for_non_replicated_merge_tree=1, cluster_for_parallel_replicas=f"t{s.slot}x{k}", max_parallel_replicas=k, parallel_replicas_local_plan=0)
        s.ready_ms = ms(t)
    def q(s, sql, **x): return s.m[0].q(sql, **(s.set | x))
    def drop(s):
        with cf.ThreadPoolExecutor(8) as ex: list(ex.map(Machine.drop, s.m))
        with GATE: FREE.append(s.slot); GATE.notify()
    def __enter__(s): return s
    def __exit__(s, *a): s.drop()
