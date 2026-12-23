"""The router. Many databases, few machines: nothing of a database runs until somebody asks.

POST /query?db=NAME with SQL. If a machine of that database is still warm it only fetches what came in since; otherwise a
spare engine (it runs already, empty, sharing its memory with all others) gets a copy of the newest version plugged in
and fetches what the ingester holds beyond it. Every answer has all rows acknowledged before the question was asked.
A folder writes waiting rows into the databases for good, only once it pays off."""
import http.server, collections, signal, faulthandler, traceback, zlib
from engine import *
ENV = lambda k, v: type(v)(os.environ.get(k, v))
KEEP, FOLD, AGE, FOLDERS, ROOM, SPARES = ENV("KEEP", 10.0), ENV("FOLD", 32 << 20), ENV("AGE", 1500.0), ENV("FOLDERS", 2), ENV("ROOM", 150), ENV("SPARES", 2)
AT, KEY = ENV("INGEST", "http://10.10.0.10:8901"), os.environ["INGEST_KEY"]
MEM, BUSY, BIG, LINGER = {"S": 6, "L": 24}, {"S": 4, "L": 2}, 50_000_000, 60.0  # GiB promised per machine, questions at once on one, rows from which a database gets a large one, seconds folded rows can still be fetched
def ingest(path, data=None, wait=15):
    end = time.time() + wait
    while True:
        try: r = urllib.request.urlopen(urllib.request.Request(AT + path, data=data, headers={"x-key": KEY}), timeout=60); return r.read(), r.headers
        except urllib.error.HTTPError as e: raise RuntimeError(e.read().decode()) from None
        except OSError:  # it restarts within a second and brings everything back
            if time.time() > end: raise
            time.sleep(.1)
class Worker:
    def __init__(s, name): s.name, s.used, s.spare, s.making = name, 0, {k: collections.deque() for k in MEM}, {k: 0 for k in MEM}
class Warm:
    "a machine that holds one database as of batch UPTO"
    def __init__(s, w, kind): s.w, s.kind, s.m, s.upto, s.users, s.last, s.lock, s.ok, s.dead = w, kind, None, 0, 1, time.time(), threading.Lock(), threading.Event(), None
class Pool:
    def __init__(s):
        s.e = {k: Engine(k) for k in MEM}; s.w = [Worker(n) for n in WORKERS]; s.c = threading.Condition(); s.warm, s.db = collections.defaultdict(list), {}; s.folding, s.forgotten, s.folded = set(), {}, {}; s.n = collections.Counter(); s.log = collections.deque(maxlen=5000); s.peak = 0
        with cf.ThreadPoolExecutor(8) as ex: list(ex.map(lambda a: s.restock(*a), [(w, k) for w in s.w for k in MEM]))
        for f in (s.clock, s.folder): threading.Thread(target=f, daemon=True).start()
    def get(s, name):
        with s.c:
            if name not in s.db:
                d = Database(s.e["S"], name)
                if not d.d["disk"]: raise KeyError(name)
                s.db[name] = d; s.forgotten[name] = d.d.get("upto", 0)
            return s.db[name]
    kind = staticmethod(lambda db: "L" if int(db.d.get("rows", 0)) >= BIG else "S")
    # room: a worker's memory is promised in whole machines; a warm one nobody uses makes way for one that is needed
    def room(s, db, kind, wait=60):
        "called with s.c held: a worker without a machine of this database, its own first, since that one's local disk knows the data"
        end = time.time() + wait; home = zlib.crc32(db.encode()) % len(s.w)
        while True:
            here = [x.w for x in s.warm[db] if x.w]; order = sorted(s.w, key=lambda w: (here.count(w), w is not s.w[home], w.used))
            for w in order:
                if w.used + MEM[kind] <= ROOM: w.used += MEM[kind]; s.peak = max(s.peak, sum(x.used for x in s.w)); return w
            idle = sorted((x for l in s.warm.values() for x in l if not x.users and x.ok.is_set()), key=lambda x: x.last)
            if idle: s.n["made way"] += 1; s.retire(idle[0]); continue
            s.n["waited for room"] += 1
            if time.time() > end: raise RuntimeError("no room on any worker")
            s.c.wait(1)
    def retire(s, x):
        "called with s.c held; no new question gets it, and it goes when the last one is done"
        for l in s.warm.values():
            if x in l: l.remove(x)
        x.dead = x.dead or "retired"
        if not x.users and x.m: m, x.m = x.m, None; threading.Thread(target=s.gone, args=(m, x.w, x.kind)).start()
    def gone(s, m, w, kind):
        try: m.drop()
        except Exception: traceback.print_exc()
        with s.c: w.used -= MEM[kind]; s.c.notify_all()
    def restock(s, w, kind):
        "spares are empty engines: they cost promised memory only while they are few, and make opening a database faster"
        while True:
            with s.c:
                if len(w.spare[kind]) + w.making[kind] >= (SPARES if kind == "S" else 1): return
                w.making[kind] += 1
            m = None
            try: m = s.e[kind].fork(w.name, "spare-" + kind, alone=True); m.ready(20)
            except Exception: print("no new spare:", w.name, kind, repr(__import__("sys").exc_info()[1])[-160:], flush=True); m and threading.Thread(target=m.drop).start(); m = None; time.sleep(1)
            with s.c: w.making[kind] -= 1; m and w.spare[kind].append(m)
    def engine(s, w, kind):
        with s.c: m = w.spare[kind].popleft() if w.spare[kind] else None
        threading.Thread(target=s.restock, args=(w, kind)).start()
        s.n["from a spare" if m else "no spare left"] += 1
        return m or s.e[kind].fork(w.name, "q", alone=True)
    def fill(s, db, m, d):
        t = time.time(); c = copy(d["version"] or d["disk"], db.name + "-q"); s.e["S"].plug(m, c, d["tables"], t); db.check(m, d)
    def feed(s, db, x, upto=None):
        "bring a machine up to the last acknowledged batch"
        with x.lock:
            b, h = ingest(f"/delta?db={db.name}&after={x.upto}"); n = int(h["x-rows"])
            # rows are forgotten there only a while after a version holds them; a machine older than what is forgotten has missed some
            if s.forgotten.get(db.name, 0) > x.upto: raise Stale("the machine is older than what the ingester still holds")
            if n: urllib.request.urlopen(urllib.request.Request(f"http://{x.m.address()}:8123/?" + urllib.parse.urlencode({"query": "INSERT INTO events FORMAT Native"}), data=b, method="POST"), timeout=300).read(); x.upto = int(h["x-upto"])
            return n
    def query(s, name, sql):
        db = s.get(name)
        for left in (2, 1, 0):
            t = time.time(); x = None; new = False
            with s.c:
                l = [w for w in s.warm[name] if not w.dead]
                x = min(l, key=lambda w: w.users) if l else None
                if x and x.users < BUSY[x.kind]: x.users += 1
                else:
                    kind = s.kind(db); x = Warm(None, kind); new = True; s.warm[name].append(x)
                    try: x.w = s.room(name, kind)
                    except BaseException: x in s.warm[name] and s.warm[name].remove(x); x.dead = "no room"; x.ok.set(); raise
            r = {"warm": not new, "worker": x.w and x.w.name, "size": x.kind}
            try:
                if new:
                    try:
                        with db.lock: d = db.d
                        x.m = s.engine(x.w, x.kind); r["engine_ms"] = ms(t); s.fill(db, x.m, d); x.upto = d.get("upto", 0)
                    except BaseException as e: x.dead = str(e) or repr(e); raise
                    finally: x.ok.set()
                else:
                    x.ok.wait(60)
                    if x.dead and not x.m: raise RuntimeError(x.dead)
                r["open_ms"] = ms(t); t1 = time.time(); r["rows_fetched"] = s.feed(db, x); r["fetch_ms"] = ms(t1); t1 = time.time()
                a = x.m.q(sql, timeout=300); r |= {"query_ms": ms(t1), "total_ms": ms(t)}; s.n["warm" if not new else "opened"] += 1; s.log.append((time.time(), name, r)); return a, r
            except (Stale, RuntimeError, OSError) as e:
                # a question that is wrong is told so; a machine that is outdated or broken is replaced and the question asked again
                if "DB::Exception" in str(e) and new is not None and "MEMORY_LIMIT" not in str(e): raise
                s.n["stale" if isinstance(e, Stale) else "tried again"] += 1
                if not isinstance(e, Stale): print("again:", name, repr(e)[:300], flush=True)
                x.dead = x.dead or "stale"
                if not left: raise
            finally:
                with s.c:
                    x.users -= 1; x.last = time.time()
                    if x.dead or not x.m:
                        if x.m: s.retire(x)
                        else:
                            if x in s.warm[name]: s.warm[name].remove(x)
                            if new and x.w: x.w.used -= MEM[x.kind]
                    s.c.notify_all()
    def clock(s):
        while True:
            time.sleep(.5)
            with s.c:
                for l in list(s.warm.values()):
                    for x in list(l):
                        if not x.users and x.ok.is_set() and time.time() - x.last > KEEP: s.retire(x)
    # folding: rows that wait go into the database's own disk
    def fold(s, name):
        db = s.get(name); w = None; kind = s.kind(db); t = time.time()
        try:
            with s.c: w = s.room(name, kind, 300)
            got = []
            def work(m):
                x = Warm(w, kind); x.m, x.upto = m, db.d.get("upto", 0); got.append(s.feed(db, x)); got.append(x.upto)
                if int(m.q("SELECT count() FROM system.parts WHERE active")) > 12: m.q("OPTIMIZE TABLE events SETTINGS optimize_throw_if_noop=0")
            r = db.write(work, w.name, upto=lambda: got[1], opened=lambda disk, tables: s.take(w, kind, disk, tables), gone=lambda m: s.gone(m, w, kind)); w = None
            threading.Timer(LINGER, s.forget, (name, db.d["upto"])).start(); s.folded[name] = time.time(); s.n["folds"] += 1; s.n["rows folded"] += got[0]; s.n["fold ms"] += r["awake_ms"]; print("folded", name, got[0], json.dumps(r), flush=True)
        except Exception as e: s.n["folds failed"] += 1; print("a fold failed, its rows stay where they are:", name, repr(e)[:300], flush=True); traceback.print_exc()
        finally:
            with s.c: s.folding.discard(name); s.c.notify_all()
    def forget(s, name, upto):
        "said here first, so that whoever fetches meanwhile notices"
        s.forgotten[name] = max(upto, s.forgotten.get(name, 0))
        try: ingest(f"/commit?db={name}&upto={upto}", b"", 60)
        except Exception as e: print("forgetting is left to the next fold:", name, repr(e)[:200], flush=True)
    def take(s, w, kind, disk, tables): m = s.engine(w, kind); s.e[kind].plug(m, disk, tables, time.time()); return m
    def folder(s):
        while True:
            time.sleep(1)
            try: st = json.loads(ingest("/stats")[0])["dbs"]
            except Exception as e: print("stats:", e, flush=True); continue
            # each database has a threshold of its own, so that they do not all come due together
            due = sorted((-d["bytes"], n) for n, d in st.items() if d["rows"] and time.time() - s.folded.get(n, 0) > LINGER + 5 and (d["bytes"] > FOLD * (.5 + zlib.crc32(n.encode()) % 100 / 200) or d["age_s"] > AGE * (.5 + zlib.crc32(n.encode()) % 100 / 200)))
            for _, n in due:
                with s.c:
                    if n in s.folding or len(s.folding) >= FOLDERS: continue
                    s.folding.add(n)
                threading.Thread(target=s.fold, args=(n,)).start()
    def stats(s):
        with s.c: return {"machines": {w.name: {"promised_gib": w.used, "spares": {k: len(v) for k, v in w.spare.items()}} for w in s.w}, "warm": {n: len(l) for n, l in s.warm.items() if l}, "peak_promised_gib": s.peak, "folding": list(s.folding), "host": HOST(), "count": dict(s.n)}
def HOST():
    "of the worker this runs on: cpu seconds spent and waited since boot, memory in use"
    c = [int(x) / 100 for x in open("/proc/stat").readline().split()[1:9]]; m = {l.split(":")[0]: int(l.split()[1]) >> 10 for l in open("/proc/meminfo")}
    return {"busy_s": c[0] + c[1] + c[2] + c[5] + c[6], "all_s": sum(c), "used_mb": m["MemTotal"] - m["MemAvailable"]}
class Stale(Exception): pass
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(s, *a): pass
    def out(s, code, body, **h):
        body = body if isinstance(body, bytes) else body.encode(); s.send_response(code); [s.send_header(k, v) for k, v in h.items()]; s.send_header("Content-Length", str(len(body))); s.end_headers(); s.wfile.write(body)
    def do_POST(s):
        u = urllib.parse.urlparse(s.path); a = dict(urllib.parse.parse_qsl(u.query)); body = s.rfile.read(int(s.headers.get("Content-Length", 0)))
        if s.headers.get("x-key") != KEY: return s.out(401, "the key is missing or wrong\n")
        try:
            if u.path == "/query": r, x = P.query(a["db"], body.decode()); s.out(200, r + "\n", **{"X-Forkdb": json.dumps(x)})
            else: s.out(404, "no such path\n")
        except KeyError as e: s.out(404, f"no database {e}\n")
        except Exception as e: s.out(500, str(e)[:2000] + "\n")
    def do_GET(s): s.out(200, json.dumps(P.stats()) + "\n") if s.headers.get("x-key") == KEY else s.out(401, "the key is missing or wrong\n")
class Server(http.server.ThreadingHTTPServer): request_queue_size = 512; daemon_threads = True
if __name__ == "__main__":
    faulthandler.register(signal.SIGUSR1); open("pool.pid", "w").write(str(os.getpid())); t = time.time(); P = Pool()
    print("ready after", ms(t), "ms", flush=True); Server((os.environ.get("LISTEN", "10.10.0.20"), 8900), H).serve_forever()
