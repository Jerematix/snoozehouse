"""forkdb: the database is a snapshot, a heavy query is a fork of it.

A writer holds the data and sleeps. Inserts are collected and written in batches: the writer wakes, writes, is
captured, sleeps again. Every query runs on machines of its own, started from the newest snapshot, and thrown away."""
import json, os, subprocess, threading, time, urllib.request, urllib.parse, concurrent.futures as cf
ms = lambda t: round((time.time() - t) * 1000)
def vx(*a, check=True, inp=None, timeout=300):
    r = subprocess.run(["vx", *map(str, a)], capture_output=True, text=True, timeout=timeout, input=inp)
    if check and r.returncode: raise RuntimeError(f"vx {' '.join(map(str, a))}: {r.stderr.strip()} {r.stdout.strip()}")
    return r.stdout
def made(*a): return json.loads(vx(*a[:2], "--json", *a[2:]))["id"]
class Machine:
    def __init__(s, id): s.id = id; s.ip = None
    def sh(s, c, check=True): return vx("machine", "exec", s.id, "--", "bash", "-c", c, check=check)
    def address(s):
        while not s.ip:
            s.ip = (s.sh("hostname -I", check=False).split() or [None])[0]
        return s.ip
    def q(s, sql, timeout=900, data=None, **settings):
        u = f"http://{s.address()}:8123/?" + urllib.parse.urlencode({"query": sql, **settings})
        try: return urllib.request.urlopen(urllib.request.Request(u, data=(data or "").encode(), method="POST"), timeout=timeout).read().decode().strip()
        except urllib.error.HTTPError as e: raise RuntimeError(e.read().decode()[:600]) from None
    def ready(s, wait=600):
        end = time.time() + wait
        while time.time() < end:
            try: return s.q("SELECT 1", timeout=2)
            except (OSError, RuntimeError): time.sleep(.01)
        raise RuntimeError("clickhouse does not answer")
    def drop(s):
        vx("machine", "stop", s.id, "--force", check=False); vx("machine", "wait", s.id, "stopped", check=False, timeout=60)
        for _ in range(100):
            if subprocess.run(["vx", "machine", "remove", s.id, "--disks", "all"], capture_output=True).returncode == 0: return
            time.sleep(.1)
        raise RuntimeError(f"cannot remove {s.id}")
TIDY = ["SYSTEM DROP MARK CACHE", "SYSTEM DROP UNCOMPRESSED CACHE", "SYSTEM DROP COMPILED EXPRESSION CACHE", "SYSTEM DROP QUERY CACHE", "SYSTEM JEMALLOC PURGE"]
class ForkDB:
    def __init__(s, writer, net): s.w, s.net, s.point, s.n, s.lock = Machine(writer), net, None, 0, threading.Lock()
    def snapshot(s, m, name, tidy=True):
        t = time.time()
        if tidy: [m.q(x) for x in TIDY]; m.sh("sync; echo 3 > /proc/sys/vm/drop_caches")
        t1 = time.time(); p = made("machine", "capture", m.id, "--name", name); t2 = time.time(); vx("point", "wait", p)
        return {"id": p, "disks": {d["name"]: d["disk"] for d in json.loads(vx("point", "get", p, "--json"))["disks"]}}, {"tidy_ms": round((t1 - t) * 1000), "capture_ms": round((t2 - t1) * 1000), "usable_after_ms": ms(t2)}
    def write(s, sql, data=None, awake=False):
        "one batch: wake, write, snapshot, sleep; queries see it from the next fork on"
        t = time.time(); r = {}
        if not awake: vx("machine", "wake", s.w.id, "--wait"); s.w.ready(); r["wake_ms"] = ms(t)
        t1 = time.time(); s.w.q(sql, data=data); r["insert_ms"] = ms(t1)
        p, x = s.snapshot(s.w, "db"); old, s.point = s.point, p; r |= x
        t2 = time.time(); vx("machine", "hibernate", s.w.id, "--wait"); r["sleep_ms"] = ms(t2); r["awake_total_ms"] = ms(t)
        if old: vx("point", "remove", old["id"], check=False)
        return r
    def fork(s, point=None, on=None):
        p = point or s.point
        with s.lock: s.n += 1; n = f"q{s.n}"
        t = time.time(); d = {k: made("disk", "copy", v, "--name", f"{n}-{k}") for k, v in p["disks"].items()}; [vx("disk", "wait", i) for i in d.values()]
        m = Machine(made("machine", "create", d["boot"], "--point", p["id"], "--name", n, "--net", "eth0=" + s.net, "--block", f"data={d['data']}:/var/lib/clickhouse", *(["--on", on] if on else []), "--wait")); a = ms(t); m.ready()
        return m, {"fork_ms": a, "answers_ms": ms(t)}
    def forks(s, k, point=None):
        with cf.ThreadPoolExecutor(k) as ex: return list(ex.map(lambda _: s.fork(point), range(k)))
    def spread(s, ms_, map_sql, reduce_sql):
        """one query over several forks: each takes the granules whose number falls to it and returns aggregate states,
        the first merges them. {part} and {states} are filled in here."""
        k = len(ms_); parts = [map_sql.format(part=f"(cityHash64(_part, intDiv(_part_offset, 65536)) % {k}) = {i}") for i in range(k)]
        union = " UNION ALL ".join(f"SELECT * FROM remote('{m.address()}', view({p}))" for m, p in zip(ms_, parts))
        return ms_[0].q(reduce_sql.format(states=f"({union})"), max_threads=os.cpu_count())
