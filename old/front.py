"""The small part that never sleeps. POST /insert?db=NAME with JSON lines: kept on disk, fsynced, answered. The database
stays asleep; every FLUSH seconds, or at BYTES, the buffer becomes one block in it. POST /query?db=NAME with SQL: a fork
of the newest version takes in what still waits in the buffer, so it is up to date, answers, and is thrown away.
A version names the last buffer file it holds, written in one step with it, so nothing is counted twice or lost."""
import http.server, collections, signal, faulthandler, traceback
from engine import *
FLUSH, BYTES, DIR = float(os.environ.get("FLUSH", 300)), int(os.environ.get("BYTES", 64 << 20)), os.path.expanduser("~/buffer")
class Buffer:
    def __init__(s, db):
        s.db, s.dir, s.lock, s.busy, s.first = db, f"{DIR}/{db.name}", threading.RLock(), threading.Lock(), None; os.makedirs(s.dir, exist_ok=True)
        s.seq = max([int(x) for x in os.listdir(s.dir) if x.isdigit()] + [db.d.get("upto", 0)]) + 1; s.f = None; s.awake = 0; s.log = collections.deque(maxlen=50); s.first = time.time() if s.waiting() else None
    def add(s, body):
        if not body.endswith(b"\n"): body += b"\n"
        with s.lock:
            if not s.f: s.f = open(f"{s.dir}/{s.seq}", "ab"); s.first = s.first or time.time()
            s.f.write(body); s.f.flush(); os.fsync(s.f.fileno())
    def cut(s):
        "close the file being written; what comes after goes to the next one"
        with s.lock:
            if s.f: s.f.close(); s.f = None; s.seq += 1
            return s.seq - 1
    def waiting(s, upto=1 << 60): return sorted(int(x) for x in os.listdir(s.dir) if x.isdigit() and s.db.d.get("upto", 0) < int(x) <= upto)
    def read(s, files): return b"".join(open(f"{s.dir}/{x}", "rb").read() for x in files)
    def feed(s, m, body):
        if body: urllib.request.urlopen(urllib.request.Request(f"http://{m.address()}:8123/?" + urllib.parse.urlencode({"query": "INSERT INTO events FORMAT JSONEachRow"}), data=body, method="POST"), timeout=600).read()
        return body.count(b"\n")
    def flush(s):
        with s.busy:
            with s.lock: upto = s.cut(); files = s.waiting(upto); s.first = None
            if not files: return
            n = []
            try: r = s.db.write(lambda m: n.append(s.feed(m, s.read(files))), ON(), upto)
            except Exception as e: s.first = time.time() - FLUSH + 1; print("a flush failed, its files stay and it is tried again:", str(e)[:160], flush=True); return
            for x in files: os.remove(f"{s.dir}/{x}")
            s.awake += r["awake_ms"] / 1000; s.log.append({"at": time.time(), "rows": n[0]} | r); print("flushed", n[0], "rows", len(files), "files, awake", r["awake_ms"], "ms", flush=True)
    def query(s, sql):
        "never waits for a writer: the version and what is not in it yet are taken at one instant"
        t = time.time(); m = s.db.reader(ON(), also=lambda: (s.cut(), s.read(s.waiting()))[1])
        try: n = s.feed(m, m.also); t1 = time.time(); return m.q(sql), {"ready_ms": round((t1 - t) * 1000), "query_ms": ms(t1), "rows_from_buffer": n, "forked": m.steps}
        finally: threading.Thread(target=m.drop).start()
    def wide(s, sql, k):
        "over K workers: they must hold the same bytes, so what waits in the buffer is written first"
        if s.waiting(): s.flush()
        with s.db.team(k) as T: t = time.time(); return T.q(sql), {"ready_ms": T.ready_ms, "query_ms": ms(t), "workers": k}
    def due(s): return s.first and (time.time() - s.first > FLUSH or sum(os.path.getsize(f"{s.dir}/{x}") for x in s.waiting()) > BYTES)
N = [0]
def ON(): N[0] += 1; return WORKERS[N[0] % len(WORKERS)]
E, B, L, T0 = Engine(), {}, threading.Lock(), time.time()
def buf(name):
    with L:
        if name not in B:
            d = Database(E, name)
            if not d.d["disk"]: raise KeyError(name)
            B[name] = Buffer(d)
        return B[name]
class H(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    def log_message(s, *a): pass
    def out(s, code, body, **h):
        body = body if isinstance(body, bytes) else body.encode(); s.send_response(code); [s.send_header(k, v) for k, v in h.items()]; s.send_header("Content-Length", str(len(body))); s.end_headers(); s.wfile.write(body)
    def do_POST(s):
        u = urllib.parse.urlparse(s.path); a = dict(urllib.parse.parse_qsl(u.query)); body = s.rfile.read(int(s.headers.get("Content-Length", 0)))
        try:
            b = buf(a["db"])
            if u.path == "/insert": b.add(body); s.out(200, "ok\n")
            elif u.path == "/query": k = int(a.get("workers", 1)); r, x = b.wide(body.decode(), k) if k > 1 else b.query(body.decode()); s.out(200, r + "\n", **{"X-Forkdb": json.dumps(x)})
            elif u.path == "/flush": b.flush(); s.out(200, "ok\n")
            else: s.out(404, "no such path\n")
        except KeyError as e: s.out(404, f"no database {e}\n")
        except Exception as e: traceback.print_exc(); s.out(500, str(e)[:2000] + "\n")
    def do_GET(s): s.out(200, json.dumps({n: {"waiting_files": len(b.waiting()), "awake_s": round(b.awake, 2), "of_s": round(time.time() - T0), "flushes": list(b.log)} for n, b in B.items()}) + "\n")
def clock():
    while True:
        time.sleep(1)
        for b in list(B.values()):
            if b.due() and not b.busy.locked(): threading.Thread(target=lambda b=b: b.flush()).start()
if __name__ == "__main__":
    faulthandler.register(signal.SIGUSR1); open("front.pid", "w").write(str(os.getpid()))
    threading.Thread(target=clock, daemon=True).start(); http.server.ThreadingHTTPServer(("127.0.0.1", 8900), H).serve_forever()
