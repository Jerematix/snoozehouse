"""Runs on every worker. It keeps the engines parked here and says so at the gate twice a second. One node leads: it opens
databases on all workers, answers what the gate sends on, and writes waiting rows away. When it is gone the next one
takes over; nothing it knew is needed, since what counts is kept at the gate.

A question: a spare engine (it runs already, empty, sharing its memory with all others) gets a copy of the newest version
plugged in and fetches what the gate holds beyond it. It stays warm for a while. Every answer has all rows acknowledged
before the question was asked."""
import collections, contextlib, faulthandler, http.server, signal, sys, traceback, zlib
import archive; from vm import *
ENV = lambda k, v: type(v)(os.environ.get(k, v))
KEEP, FOLD, AGE, ROOM, SPARES = ENV("KEEP", 15.0), ENV("FOLD", 16 << 20), ENV("AGE", 1500.0), ENV("ROOM", 150), ENV("SPARES", 2)
BUSY, BIG, LINGER = {"S": 4, "L": 2}, 50_000_000, 60.0  # questions at once on a machine, rows that make a database large, seconds folded rows can still be fetched
ME, ADDR = os.environ["ME"], os.environ["ADDR"]
class Stale(Exception): pass
class Elsewhere(Exception): pass
class Worker:
    def __init__(s, name, cores): s.name, s.cores, s.used, s.leaving, s.down = name, cores, 0, False, False; s.spare, s.making = {k: collections.deque() for k in KINDS}, {k: 0 for k in KINDS}; s.run, s.by, s.wait, s.ms = 0, collections.Counter(), [], set()
class Warm:
    "a machine that holds one database as of batch UPTO"
    def __init__(s, w, kind): s.w, s.kind, s.m, s.upto, s.users, s.last, s.lock, s.ok, s.dead = w, kind, None, 0, 1, time.time(), threading.Lock(), threading.Event(), None
class Pool:
    def __init__(s, epoch, engines, kept, workers):
        s.epoch, s.e = epoch, engines; s.placing = threading.Lock(); s.c = threading.Condition(); s.w, s.warm, s.db = {}, collections.defaultdict(list), {}; s.kept = kept
        s.folding, s.forgotten, s.folded, s.use = set(), {}, {}, {}; s.n = collections.Counter(); s.over = False
        s.sweep(workers); s.workers(workers)
        for f in (s.clock, s.folder): threading.Thread(target=f, daemon=True).start()
    def save(s, name, body): gate(f"/kv/{name}?epoch={s.epoch}", body.encode(), "PUT"); s.kept[name] = body
    def sweep(s, workers):
        "machines the one before left behind; their disks go with them"
        old = [m for m in listed("machine") if not m["name"].startswith("parked") and m.get("on") in workers]
        with cf.ThreadPoolExecutor(16) as ex: list(ex.map(lambda m: Machine(m["id"]).drop(), old))
        keep = {d[k] for n, v in s.kept.items() if n.startswith("db-") for d in [json.loads(v)] for k in ("disk", "version")} | {x.get("disk") for m in listed("machine") for x in m["shape"]["devices"]}
        ours = lambda n: n == "q" or n.endswith(("-q", "-next", "-version")) or n.startswith(("spare-", "parked-", "engine-boot")); young = time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(time.time() - 180))
        left = [d["id"] for d in listed("disk") if ours(d.get("name") or "") and not d["frozen"] and d["made"] < young and d["id"] not in keep]
        with cf.ThreadPoolExecutor(8) as ex: list(ex.map(lambda d: vx("disk", "remove", d, check=False), left))
        print("cleared away", len(old), "machines", len(left), "disks", flush=True)
    def workers(s, now):
        "called with what the gate says: who is there, who will leave"
        with s.c:
            for n, v in now.items():
                if n not in s.w:
                    w = s.w[n] = Worker(n, v["cores"]); print("worker", n, "came", flush=True)
                    threading.Thread(target=s.welcome, args=(w,)).start()
                if v["leaving"] and not s.w[n].leaving:
                    w = s.w[n]; w.leaving = True; print("worker", n, "will leave", flush=True)
                    for x in [x for l in s.warm.values() for x in l if x.w is w and x.ok.is_set()]: s.retire(x)
                    for q in w.spare.values():
                        while q: threading.Thread(target=q.popleft().drop).start()
            for n in [n for n in s.w if n not in now]:
                w = s.w.pop(n); w.down = True; print("worker", n, "is gone", flush=True); s.n["workers gone"] += 1; threading.Timer(5, s.farewell, (n,)).start()
                for x in [x for l in s.warm.values() for x in l if x.w is w]:
                    x.dead = "its worker is gone"; s.warm_out(x)
                for m in w.ms: m.gone()
                for q in w.spare.values(): q.clear()
            s.c.notify_all()
    def welcome(s, w):
        "it may have been away for a moment only, and be excluded for that"
        with s.placing: vx("node", "include", w.name, check=False)
        for k in KINDS: threading.Thread(target=s.restock, args=(w, k)).start()
    def farewell(s, n):
        "until it is back, the cluster gives it nothing to do either"
        with s.placing:
            if n not in s.w and not s.over: vx("node", "exclude", n, check=False)
    def live(s): return [w for w in s.w.values() if not w.leaving]
    def get(s, name):
        with s.c:
            if name not in s.db:
                c = s.kept.get("customer-" + name) or gate("/kv/customer-" + name)[0].decode()
                if not c: raise KeyError(name)
                s.kept["customer-" + name] = c; d = s.kept.get("db-" + name); s.db[name] = Database(name, json.loads(c), d and json.loads(d), s.save, s.kept["blank"]); s.forgotten[name] = s.db[name].d["upto"]
            return s.db[name]
    kind = staticmethod(lambda db: "L" if int(db.d["rows"]) >= BIG else "S")
    # room: a worker's memory is promised in whole machines; a warm one nobody uses makes way for one that is needed
    def room(s, db, kind, wait=60):
        """called with s.c held: a worker without a machine of this database, one with processors free, its own first (each
        database has an order of workers of its own, which stays as others come and go), since that one's disk knows the data"""
        end = time.time() + wait
        while True:
            here = [x.w for x in s.warm[db] if x.w]; order = sorted(s.live(), key=lambda w: (here.count(w), w.run + sum(c for _, c in w.wait) >= w.cores * 2, -zlib.crc32(f"{db}@{w.name}".encode())))
            for w in order:
                if w.used + KINDS[kind][1] <= ROOM: w.used += KINDS[kind][1]; return w
            idle = sorted((x for l in s.warm.values() for x in l if not x.users and x.ok.is_set() and not x.dead), key=lambda x: x.last)
            if idle: s.n["made way"] += 1; s.retire(idle[0]); s.c.wait(.2); continue
            if time.time() > end: raise RuntimeError("no room on any worker")
            s.c.wait(1)
    def warm_out(s, x):
        for l in s.warm.values():
            if x in l: l.remove(x)
    def retire(s, x):
        "called with s.c held; no new question gets it, and it goes when the last one is done"
        s.warm_out(x); x.dead = x.dead or "retired"
        if not x.users and x.m: m, x.m = x.m, None; threading.Thread(target=s.gone, args=(m, x.w, x.kind)).start()
    def gone(s, m, w, kind):
        for left in (2, 1, 0):
            try: m.drop(); break
            except Exception as e: print("not dropped:", w.name, left, "tries left", repr(e)[:160], flush=True)
        with s.c: w.ms.discard(m); w.used -= KINDS[kind][1]; s.c.notify_all()
    def restock(s, w, kind):
        "spares are empty engines, kept few"
        fails = 0
        while not (w.down or w.leaving or s.over) and fails < 5:
            with s.c:
                if len(w.spare[kind]) + w.making[kind] >= (SPARES if kind == "S" else 1): return
                w.making[kind] += 1
            m = None
            try: m = s.e[kind].fork(w.name, "spare-" + kind); m.ready(20)
            except Exception as e: print("no new spare:", w.name, kind, repr(e)[-200:], flush=True); m and threading.Thread(target=m.drop).start(); m = None; fails += 1; time.sleep(1)
            with s.c:
                w.making[kind] -= 1
                if m and not (w.down or w.leaving): w.spare[kind].append(m); m = None
            if m: m.drop()
    def engine(s, w, kind):
        with s.c: m = w.spare[kind].popleft() if w.spare[kind] else None
        threading.Thread(target=s.restock, args=(w, kind)).start(); s.n["from a spare" if m else "no spare left"] += 1
        m = m or s.e[kind].fork(w.name)
        with s.c: w.ms.add(m); w.down and m.gone()
        return m
    def open(s, db, w, kind):
        d = db.disk(); m = s.engine(w, kind)
        try: plug(m, copy(d["version"] or d["disk"], db.name + "-q"), db.tables()); db.check(m, d); return m, d
        except BaseException: threading.Thread(target=m.drop).start(); raise
    def restore(s, name):
        "from nothing but the customer's place in the bucket and the key: a new disk, the parts, a new version"
        t = time.time(); db = s.get(name); d0 = db.d; got = json.loads(archive.ask("GET", name, f"{name}/version.json").read()); kind = "L" if int(got["rows"]) >= BIG else "S"
        with s.c: w = s.room(name, kind, 300)
        m = s.engine(w, kind)
        try:
            db.d = d0 | {"disk": None} | got; d = db.disk()["disk"]; c = copy(d, name + "-next"); plug(m, c, db.tables()); m.q("DETACH TABLE events SYNC"); archive.fetch(db, m, got); m.q("ATTACH TABLE events"); db.check(m, got)
            m.q("DETACH TABLE events SYNC"); m.sh("sync"); vx("machine", "unplug", m.id, "data"); v = copy(c, name + "-version"); d1 = db.d | {"version": v}; db.save(d1); db.d = d1
            for o in (c, d0["disk"], d0["version"]): o and vx("disk", "remove", o, check=False)
            return {"rows": got["rows"], "parts": len(got["parts"]), "ms": ms(t)}
        except BaseException: db.d = d0; raise
        finally: s.gone(m, w, kind)
    def feed(s, db, x):
        "bring a machine up to the last acknowledged batch"
        with x.lock:
            b, h = gate(f"/delta?db={db.name}&after={x.upto}", wait=30); n = int(h["x-rows"])
            # rows are forgotten there only a while after a version holds them; a machine older than what is forgotten has missed some
            if s.forgotten.get(db.name, 0) > x.upto: raise Stale("the machine is older than what the gate still holds")
            if n: x.m.q("INSERT INTO events FORMAT Native", data=b); x.upto = int(h["x-upto"])
            return n
    # processors: each worker lets twice its cores be asked for at once. Who used least lately goes first, and nobody gets more
    # than half of a worker others want too (three quarters if nobody does), so a customer with large scans slows himself before he slows the others
    def used(s, db, add=0.0):
        t, u = s.use.get(db, (time.time(), 0.0)); u = u * .5 ** ((time.time() - t) / 10) + add; s.use[db] = (time.time(), u); return u
    @contextlib.contextmanager
    def turn(s, w, db, cost, may_move):
        me = (db, cost); t = time.time(); others = lambda n: any(c for d, c in w.by.items() if d != n) or any(d != n for d, _ in w.wait); fits = lambda x: w.run + x[1] <= w.cores * 2 and w.by[x[0]] + x[1] <= max(w.cores * (1 if others(x[0]) else 1.5), x[1])
        with s.c:
            w.wait.append(me)
            try:
                while not (fits(me) and min((x for x in w.wait if fits(x)), key=lambda x: s.used(x[0])) is me):
                    if w.down: raise OSError("its worker is gone")
                    if may_move and time.time() - t > .5 and any(o is not w and o.run + cost <= o.cores and not o.wait and o.used + KINDS["L"][1] <= ROOM for o in s.live()): raise Elsewhere()
                    s.c.wait(.25)
            finally: w.wait = [x for x in w.wait if x is not me]
            w.run += cost; w.by[db] += cost; s.c.notify_all()
        t = time.time()
        try: yield
        finally:
            with s.c: w.run -= cost; w.by[db] -= cost; s.used(db, cost * (time.time() - t)); s.c.notify_all()
    def query(s, name, sql):
        db = s.get(name); t0 = time.time(); moved = tries = 0; avoid = None
        while True:
            t = time.time(); x = None; new = False
            with s.c:
                while not s.live():
                    if time.time() - t0 > 60: raise RuntimeError("no worker")
                    s.c.wait(1)
                l = [w for w in s.warm[name] if not w.dead and w.users < BUSY[w.kind] and (w.w is None or not w.w.leaving) and not (avoid and w.w is avoid)]; x = min(l, key=lambda w: (w.users + (sum(c for _, c in w.w.wait) if w.w else 0)), default=None)
                if x: x.users += 1
                else:
                    kind = s.kind(db); x = Warm(None, kind); new = True; s.warm[name].append(x)
                    try: x.w = s.room(name, kind)
                    except BaseException as e: s.warm_out(x); x.dead = str(e); x.ok.set(); raise
            r = {"warm": not new, "size": x.kind}
            try:
                if new:
                    try: x.m, d = s.open(db, x.w, x.kind); x.upto = d["upto"]
                    except BaseException as e: x.dead = x.dead or str(e) or repr(e); raise
                    finally: x.ok.set()
                elif not x.ok.wait(60) or not x.m: raise RuntimeError(x.dead or "opening took too long")
                r["worker"] = x.w.name; r["open_ms"] = ms(t); t1 = time.time()
                with s.turn(x.w, name, KINDS[x.kind][0], moved < 2):
                    r["waited_ms"] = ms(t1); t1 = time.time(); r["rows_fetched"] = s.feed(db, x); r["fetch_ms"] = ms(t1); t1 = time.time()
                    a = x.m.q(sql, user="customer"); r |= {"query_ms": ms(t1), "total_ms": ms(t0)}
                s.n["opened" if new else "warm"] += 1; return a, r
            except Elsewhere: moved += 1; avoid = x.w; s.n["moved"] += 1
            except (Stale, RuntimeError, OSError, subprocess.TimeoutExpired) as e:
                # a question that is wrong is told so; a machine that is outdated or broken is replaced and the question asked again
                if isinstance(e, Said) and "MEMORY_LIMIT" not in str(e): raise
                tries += 1; s.n["stale" if isinstance(e, Stale) else "tried again"] += 1; x.dead = x.dead or str(e)[:100] or "broken"
                if not isinstance(e, Stale): print("again:", name, repr(e)[:260], flush=True)
                if tries > 3: raise
            finally:
                with s.c:
                    x.users -= 1; x.last = time.time()
                    if x.dead or not x.m:
                        if x.m: s.retire(x)
                        else:
                            s.warm_out(x)
                            if new and x.w: x.w.used -= KINDS[x.kind][1]
                    s.c.notify_all()
    def clock(s):
        while not s.over:
            time.sleep(.5)
            with s.c:
                for x in [x for l in s.warm.values() for x in l if not x.users and x.ok.is_set() and time.time() - x.last > KEEP]: s.retire(x)
    # folding: rows that wait go into the database's own disk, and into the customer's place in the bucket
    def fold(s, name, sql=(), kind=None, bulk=False):
        """on a copy of the newest version. Until it is recorded at the gate nothing points at it: if anything fails before, the
        old version and the waiting rows are as they were"""
        w = m = None; t = time.time(); new = {}; db = s.get(name); d0 = db.disk(); kind = kind or s.kind(db); T = {}; step = time.time(); held = False
        def took(k): nonlocal step; T[k] = ms(step); step = time.time()
        try:
            with s.c: w = s.room(name, kind, 300); held = True
            m = s.engine(w, kind); d = copy(d0["version"] or d0["disk"], name + "-next"); plug(m, d, db.tables()); db.check(m, d0); took("open_ms")
            x = Warm(w, kind); x.m, x.upto = m, d0["upto"]; n = s.feed(db, x)
            # The scale test creates large parts in one pass. A background merge
            # here would write those synthetic rows a second time to the pool.
            if bulk: m.q("SYSTEM STOP MERGES events")
            for q in sql: m.q(q, timeout=1200)
            while sql and int(m.q("SELECT count() FROM system.merges")): time.sleep(.2)
            if not bulk and int(m.q("SELECT count() FROM system.parts WHERE active")) > 12: m.q("OPTIMIZE TABLE events SETTINGS optimize_throw_if_noop=0")
            took("write_ms"); parts = d0["parts"]
            if archive.BUCKET:
                try: parts = archive.store(db, m, d0["parts"]); new = set(parts.values()) - set(d0["parts"].values()); took("bucket_ms")
                except Exception as e: s.n["bucket failed"] += 1; print("not in the bucket this time:", name, repr(e)[:300], flush=True)
            if bulk:
                size = int(m.q("SELECT sum(bytes_on_disk) FROM system.parts WHERE active AND database='default' AND table='events'"))
                if archive.BUCKET and parts is d0["parts"]: raise RuntimeError("archive failed")
            rows = m.q(ROWS); m.q("DETACH TABLE events SYNC"); m.sh("sync"); vx("machine", "unplug", m.id, "data"); v = copy(d, name + "-version"); took("put_away_ms")
            d1 = d0 | {"version": v, "rows": rows, "upto": x.upto, "parts": parts}
            if bulk: d1["seed_bytes"] = size
            with db.lock: db.save(d1); db.d = d1
            new = {}; s.folded[name] = time.time(); s.n["folds"] += 1; s.n["rows folded"] += n; s.n["fold ms"] += ms(t); print("folded", name, n, w.name, json.dumps(T | {"all_ms": ms(t)}), flush=True)
            for o in (d, d0["version"]): o and vx("disk", "remove", o, check=False)
            if archive.BUCKET and parts is not d0["parts"]: archive.publish(db, d1, d0["parts"])
            # the gate lets go of rows only once they are in the customer's own place too, so that place is always enough
            if not archive.BUCKET or parts is not d0["parts"]: threading.Timer(LINGER, s.forget, (name, x.upto)).start()
        except Exception as e:
            s.n["folds failed"] += 1; print("a fold failed, its rows stay where they are:", name, repr(e)[:300], flush=True)
            if new: archive.clear(db, new)
            if sql: raise
        finally:
            if m: s.gone(m, w, kind)
            elif held:
                with s.c: w.used -= KINDS[kind][1]
            with s.c: s.folding.discard(name); s.c.notify_all()
    def forget(s, name, upto):
        "said here first, so that whoever fetches meanwhile notices"
        s.forgotten[name] = max(upto, s.forgotten.get(name, 0))
        try: gate(f"/commit?db={name}&upto={upto}", b"")
        except Exception as e: print("forgetting is left to the next fold:", name, repr(e)[:200], flush=True)
    def folder(s):
        while not s.over:
            time.sleep(1)
            try: st = json.loads(gate("/stats")[0])["dbs"]
            except Exception as e: print("stats:", repr(e)[:200], flush=True); continue
            # each database has a threshold of its own, so that they do not all come due together. The largest first
            some = lambda n: .5 + zlib.crc32(n.encode()) % 100 / 200; due = sorted((-d["bytes"], n) for n, d in st.items() if d["rows"] and time.time() - s.folded.get(n, 0) > LINGER + 5 and (d["bytes"] > FOLD * some(n) or d["age_s"] > AGE * some(n)))
            for _, n in due:
                with s.c:
                    if n in s.folding or len(s.folding) >= 2 * len(s.live()): continue
                    s.folding.add(n)
                threading.Thread(target=s.fold, args=(n,)).start()
    def stats(s):
        with s.c: return {"leads": ME, "epoch": s.epoch, "cores": sum(w.cores for w in s.live()), "asked_for": sum(w.run + sum(c for _, c in w.wait) for w in s.w.values()) + sum(KINDS[s.kind(s.db[n])][0] for n in s.folding if n in s.db), "machines": {w.name: {"promised_gib": w.used, "running": w.run, "waiting": len(w.wait), "leaving": w.leaving, "spares": {k: len(v) for k, v in w.spare.items()}} for w in s.w.values()},
                          "warm": {n: [x.w and x.w.name for x in l] for n, l in s.warm.items() if l}, "folding": list(s.folding), "count": dict(s.n)}
P, LEAVING, HOSTS = None, False, []
def host():
    c = [int(x) / 100 for x in open("/proc/stat").readline().split()[1:9]]; m = {l.split(":")[0]: int(l.split()[1]) >> 10 for l in open("/proc/meminfo")}
    return {"busy_s": c[0] + c[1] + c[2] + c[5] + c[6], "all_s": sum(c), "used_mb": m["MemTotal"] - m["MemAvailable"]}
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(s, *a): pass
    def out(s, code, body, **h): body = body.encode(); s.send_response(code); [s.send_header(k, v) for k, v in h.items()]; s.send_header("Content-Length", str(len(body))); s.end_headers(); s.wfile.write(body)
    def do_POST(s):
        global LEAVING
        u = urllib.parse.urlparse(s.path); a = dict(urllib.parse.parse_qsl(u.query)); body = s.rfile.read(int(s.headers.get("Content-Length", 0)))
        if s.headers.get("x-key") != KEY: return s.out(401, "the key is missing or wrong\n")
        if u.path == "/leave": LEAVING = True; return s.out(200, "ok\n")
        if u.path == "/load" and P:  # the house fills a database at once: one statement a line
            try:
                with P.c: busy = a["db"] in P.folding; P.folding.add(a["db"])
                if busy: return s.out(409, "it is being written\n")
                P.fold(a["db"], body.decode().splitlines(), a.get("size"), bulk=a.get("bulk") == "1"); return s.out(200, "ok\n")
            except Exception as e: return s.out(500, repr(e)[:1000] + "\n")
        if u.path == "/restore" and P:
            try: return s.out(200, json.dumps(P.restore(a["db"])) + "\n")
            except Exception as e: return s.out(500, repr(e)[:1000] + "\n")
        if u.path != "/query": return s.out(404, "no such path\n")
        if not P: return s.out(503, "another one leads\n")
        try: r, x = P.query(a["db"], body.decode()); s.out(200, r + "\n", **{"X-Forkdb": json.dumps(x)})
        except KeyError as e: s.out(404, f"no database {e}\n")
        except Exception as e: s.out(400 if isinstance(e, Said) else 500, (str(e) or repr(e))[:2000] + "\n")
    def do_GET(s): s.out(200, json.dumps({"host": host(), "leading": bool(P)} | (P.stats() if P else {})) + "\n") if s.headers.get("x-key") == KEY else s.out(401, "the key is missing or wrong\n")
class Server(http.server.ThreadingHTTPServer): request_queue_size = 512; daemon_threads = True
def warned():
    "a spot machine is told half a minute before it is taken away"
    global LEAVING
    while not LEAVING:
        try:
            if archive.meta("preempted?wait_for_change=true&timeout_sec=60", 90).strip() == "TRUE": LEAVING = True
        except Exception: time.sleep(1)
def main():
    global P
    faulthandler.register(signal.SIGUSR1); threading.Thread(target=follow_api, daemon=True).start(); threading.Thread(target=warned, daemon=True).start(); t = time.time()
    while '"alive"' not in vx("node", "get", ME, "--json", check=False): time.sleep(.5)
    vx("node", "include", ME, check=False); kept = json.loads(gate("/kv", wait=600)[0]); E = {k: Engine(k, json.loads(kept["engine-" + k])) for k in KINDS}
    # whatever is on this worker is of an earlier life of it
    with cf.ThreadPoolExecutor(16) as ex: list(ex.map(lambda m: Machine(m["id"]).drop(), [m for m in listed("machine") if m.get("on") == ME]))
    def park(k): m = E[k].fork(ME, "parked-" + k); m.ready(120); vx("machine", "pause", m.id)
    with cf.ThreadPoolExecutor(2) as ex: list(ex.map(park, KINDS))
    print("engines parked after", ms(t), "ms", flush=True); threading.Thread(target=Server((ADDR, 8900), H).serve_forever, daemon=True).start(); epoch = 0; heard = time.time()
    while True:
        try: b = json.loads(gate(f"/beat?who={ME}&addr={ADDR}&cores={os.cpu_count()}&epoch={epoch}&leaving={'true' if LEAVING else 'false'}", b"", wait=0, timeout=2)[0]); heard = time.time()
        except Exception as e:
            if time.time() - heard > 2: print("the gate does not answer:", repr(e)[:120], flush=True); time.sleep(1)
            time.sleep(.2); continue
        if b["leader"] == ME and not P: epoch = b["epoch"]; t = time.time(); P = Pool(epoch, E, json.loads(gate("/kv")[0]), b["workers"]) if sweeping(b) else None; print("leads, number", epoch, "after", ms(t), "ms", flush=True)
        elif P and (b["leader"] != ME or b["epoch"] != epoch):
            # what it still has running is cleared away by the one who leads now
            P.over = True; P = None; epoch = 0; print(b["leader"], "leads now", flush=True)
            if not LEAVING: os._exit(0)
        elif P: P.workers(b["workers"])
        time.sleep(.5)
def sweeping(b):
    "clearing up takes longer than a lease: keep saying that this one is here meanwhile"
    done = threading.Event(); sweeping.done = done
    def go():
        while not done.is_set() and not P:
            try: gate(f"/beat?who={ME}&addr={ADDR}&cores={os.cpu_count()}&epoch={b['epoch']}&leaving=false", b"", wait=0, timeout=2)
            except Exception: pass
            time.sleep(.5)
    threading.Thread(target=go, daemon=True).start(); return True
if __name__ == "__main__": main()
