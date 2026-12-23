"""Machines, the engine and databases, on virtax.

The engine is one warm, empty ClickHouse, captured once as a point. On every worker one fork of it is parked, so its
memory is there and all further forks share it. A database is only a disk: a fork gets a copy of it plugged in and
attaches its tables. All of a database is written with its customer's own key."""
import concurrent.futures as cf, http.client, json, os, socket, subprocess, threading, time, urllib.error, urllib.parse, urllib.request, uuid
HERE = os.path.dirname(os.path.abspath(__file__)); ms = lambda t: round((time.time() - t) * 1000)
KINDS = {"S": (4, 6), "L": (8, 24)}  # processors, GiB
AT, KEY = os.environ.get("GATE", "http://10.10.0.5:8901"), os.environ["INGEST_KEY"]; APIS = os.environ["VIRTAX_APIS"].split()
def follow_api():
    "any control node answers for the cluster; when the one in use is gone, the next is used"
    while True:
        try: socket.create_connection((APIS[0], 7400), 1).close()
        except OSError: APIS.append(APIS.pop(0))
        time.sleep(1)
def vx(*a, check=True, inp=None, timeout=120):
    r = subprocess.run(["vx", *map(str, a)], capture_output=True, text=True, timeout=timeout, input=inp, env=os.environ | {"VIRTAX_API": APIS[0]})
    if check and r.returncode: raise RuntimeError(f"vx {' '.join(map(str, a))[:200]}: {r.stderr.strip()} {r.stdout.strip()}")
    return r.stdout
def made(*a): return json.loads(vx(*a[:2], "--json", *a[2:]))["id"]
def listed(what):
    "id, name, phase and worker of each machine, or id, name of each disk"
    d = json.loads(vx(what, "list", "--json")); return d if isinstance(d, list) else next(v for v in d.values() if isinstance(v, list))
def gate(path, data=None, method=None, wait=60, timeout=60):
    "ask the front door; when it moves to another host it is away for a while"
    end = time.time() + wait
    while True:
        try: r = urllib.request.urlopen(urllib.request.Request(AT + path, data=data, method=method, headers={"x-key": KEY}), timeout=timeout); return r.read(), r.headers
        except urllib.error.HTTPError as e: raise RuntimeError(f"{path.split('?')[0]}: {e.code} {e.read().decode()[:200]}") from None
        except OSError:
            if time.time() > end: raise
            time.sleep(.1)
class Said(RuntimeError):
    "ClickHouse answered with an error"
class Machine:
    def __init__(s, id): s.id, s.ip, s.open, s.cut = id, None, set(), False
    def sh(s, c, check=True, inp=None, timeout=120): return vx("machine", "exec", s.id, "--", "bash", "-c", c, check=check, inp=inp, timeout=timeout)
    def address(s):
        end = time.time() + 20
        while not s.ip:
            s.ip = (s.sh("hostname -I", check=False).split() or [None])[0]
            if not s.ip and time.time() > end: raise RuntimeError("the machine has no address")
        return s.ip
    def q(s, sql, timeout=300, data=None, **settings):
        a = s.address()
        if s.cut: raise OSError("its worker is gone")
        c = http.client.HTTPConnection(a, 8123, timeout=min(timeout, 5)); s.open.add(c)
        try:
            c.connect(); c.sock.settimeout(timeout); c.request("POST", "/?" + urllib.parse.urlencode({"query": sql, **settings} if data is not None else settings), body=data if data is not None else sql.encode()); r = c.getresponse(); b = r.read()
            if r.status != 200: raise Said(b.decode(errors="replace")[:1500])
            return b.decode(errors="replace").removesuffix("\n")
        except http.client.HTTPException as e: raise OSError(repr(e)) from None
        finally: s.open.discard(c); c.close()
    def gone(s):
        "its worker is gone: whoever waits for an answer learns it now"
        s.cut = True
        for c in list(s.open):
            try: c.sock and c.sock.shutdown(socket.SHUT_RDWR)
            except OSError: pass
    def ready(s, wait=60):
        end = time.time() + wait
        while time.time() < end and not s.cut:
            try: return s.q("SELECT 1", timeout=2)
            except (OSError, RuntimeError): time.sleep(.01)
        raise RuntimeError("clickhouse does not answer")
    def drop(s):
        if s.cut: return  # the worker clears away what it had when it is back
        vx("machine", "stop", s.id, "--force", check=False); vx("machine", "wait", s.id, "stopped", check=False, timeout=60)
        for _ in range(100):
            if subprocess.run(["vx", "machine", "remove", s.id, "--disks", "all"], capture_output=True, env=os.environ | {"VIRTAX_API": APIS[0]}).returncode == 0: return
            time.sleep(.1)
        raise RuntimeError(f"cannot remove {s.id}")
def copy(disk, name, wait=30):
    "a copy of a disk; a worker that has just let go of it needs a moment to say so"
    end = time.time() + wait
    while True:
        try: c = made("disk", "copy", disk, "--name", name); break
        except RuntimeError as e:
            if '"conflict"' not in str(e) or time.time() > end: raise
            time.sleep(.02)
    try: vx("disk", "wait", c, timeout=wait); return c
    except BaseException: threading.Thread(target=vx, args=("disk", "remove", c), kwargs={"check": False}).start(); raise
class Engine:
    TIDY = ["SYSTEM DROP MARK CACHE", "SYSTEM DROP UNCOMPRESSED CACHE", "SYSTEM DROP COMPILED EXPRESSION CACHE", "SYSTEM DROP QUERY CACHE", "SYSTEM JEMALLOC PURGE"]
    def __init__(s, kind, d): s.kind, s.net, s.point, s.boot = kind, d["net"], d["point"], d["boot"]
    @staticmethod
    def build(net, image, kind):
        cpus, mem = KINDS[kind]; b = made("disk", "copy", image, "--name", "engine-boot"); vx("disk", "wait", b)
        m = Machine(made("machine", "create", b, "--name", "engine", "--cpus", cpus, "--memory", f"{mem}G", "--net", "eth0=" + net, "--wait", "--", "sleep", "1000000000"))
        for a, z in (("ch.xml", "config.d"), ("users.xml", "users.d")): vx("machine", "fs", "write", m.id, f"/etc/clickhouse-server/{z}/demo.xml", "--input", f"{HERE}/{a}")
        m.sh("mkdir -p /data; chattr +i /data; chown -R root /var/lib/clickhouse /var/log/clickhouse-server; (setsid clickhouse-server --config-file=/etc/clickhouse-server/config.xml >/tmp/ch.log 2>&1 </dev/null &)"); m.ready()
        m.q("SELECT uniqExact(number%1000), quantile(number) FROM numbers_mt(1000000) GROUP BY number%7 FORMAT Null"); [m.q(x) for x in Engine.TIDY]; m.sh("sync; echo 3 > /proc/sys/vm/drop_caches"); time.sleep(5)
        p = made("machine", "capture", m.id, "--name", "engine-" + kind); vx("point", "wait", p); m.drop()
        return {"net": net, "point": p, "boot": json.loads(vx("point", "get", p, "--json"))["disks"][0]["disk"]}
    def fork(s, on, name="q"):
        "a machine of its own network rules: it can start no connection to anywhere"
        b = made("disk", "copy", s.boot, "--name", name)
        try: m = Machine(made("machine", "create", b, "--point", s.point, "--name", name, "--net", "eth0=" + s.net, "--on", on, "--egress", "eth0=none"))
        except BaseException: vx("disk", "remove", b, check=False); raise
        try: vx("machine", "wait", m.id, "running", timeout=15); return m
        except BaseException: threading.Thread(target=m.drop).start(); raise
def plug(m, disk, tables):
    vx("machine", "plug", m.id, "block", "data", disk, "--mount", "/data")
    # plug answers before the disk is mounted inside: attaching then would find an empty directory
    m.sh("for i in $(seq 4000); do mountpoint -q /data && exit 0; sleep .005; done; exit 1"); m.ready(20); [m.q(x) for x in tables]
ROWS = "SELECT sum(rows) FROM system.parts WHERE active AND database='default'"
class Database:
    "a customer's columns and key, a disk, its newest version; nothing of it runs"
    def __init__(s, name, customer, d, save, blank): s.blank = blank; s.name, s.c, s.d, s.lock = name, customer, d or {"disk": None, "version": None, "rows": "0", "upto": 0, "uuid": str(uuid.uuid4()), "parts": {}}, threading.RLock(); s.save = lambda d: save("db-" + name, json.dumps(d))
    def tables(s):
        c = ", ".join(s.c["columns"].splitlines())
        return [f"ATTACH TABLE events UUID '{s.d['uuid']}' ({c}) ENGINE=MergeTree ORDER BY ({s.c['order']}) SETTINGS disk=disk(type='encrypted', algorithm='AES_128_CTR', key_hex='{s.c['key']}', disk=disk(type='local', path='/data/'))"]
    def disk(s):
        """a copy of the empty one, when it is first needed: a new customer costs nothing until then. A new disk would not do: virtax may
        ask a worker for it that is gone, excluded or not, and it is never ready"""
        with s.lock:
            if not s.d["disk"]:
                d = copy(s.blank, s.name)
                n = s.d | {"disk": d}; s.save(n); s.d = n
            return s.d
    def check(s, m, d):
        n = m.q(ROWS)
        if n != d["rows"]: raise RuntimeError(f"{s.name}: opened with {n} rows, its version has {d['rows']}")
