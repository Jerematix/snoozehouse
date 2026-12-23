"""a database that is written to all the time and sleeps: SECONDS of steady inserts through the front, queries in between
that must see every row acknowledged before them, and a writer killed in the middle"""
import random; from engine import *
secs, U = int(sys.argv[1]), "http://127.0.0.1:8900"; say = lambda *a: print(*a, flush=True)
def post(p, b): r = urllib.request.urlopen(urllib.request.Request(U + p, data=b, method="POST"), timeout=300); return r.read().decode().strip(), r.headers.get("X-Forkdb")
db = Database(Engine(), "live", load=False); [os.remove(f"{os.path.expanduser('~/buffer/live')}/{x}") for x in (os.listdir(os.path.expanduser("~/buffer/live")) if os.path.isdir(os.path.expanduser("~/buffer/live")) else [])]
db.create("20G", [("events", "org UInt32, ts DateTime, user UInt64, country LowCardinality(String), page LowCardinality(String), ms UInt32, amount Decimal(10,2)", "org, ts")]); db.save()
sent, lock, lat, stop = [0], threading.Lock(), [], time.time() + secs
def feeder():
    while time.time() < stop:
        n = 240; b = "\n".join(json.dumps({"org": random.randrange(50), "ts": int(time.time()), "user": random.randrange(10**6), "country": "DE", "page": "/p", "ms": 5, "amount": 1}) for _ in range(n)).encode(); t = time.time(); post("/insert?db=live", b)
        with lock: sent[0] += n; lat.append((time.time() - t) * 1000)
        time.sleep(.5)
def killer():
    "once a writer is at work, take its machine away"
    time.sleep(35); end = time.time() + 60
    while time.time() < end:
        w = [l.split()[0] for l in vx("machine", "list").splitlines()[1:] if l.split()[1] == "live-writer" and " running " in l]
        if w: vx("machine", "stop", w[0], "--force", check=False); say("KILLED a writer at work"); return
        time.sleep(.02)
threading.Thread(target=killer).start()
F = [threading.Thread(target=feeder) for _ in range(2)]; [f.start() for f in F]; bad, Q = 0, []
while time.time() < stop - 5:
    time.sleep(8)
    with lock: lo = sent[0]
    t = time.time(); r, x = post("/query?db=live", b"SELECT count() FROM events"); n = int(r); x = json.loads(x); hi = sent[0] + 480
    ok = lo <= n <= hi; bad += not ok; Q.append(ms(t)); say("query", n, "acknowledged before", lo, "ok" if ok else "WRONG", "total_ms", Q[-1], "of it from the buffer", x["rows_from_buffer"])
[f.join() for f in F]; post("/flush?db=live", b""); r, x = post("/query?db=live", b"SELECT count(), (SELECT count() FROM system.parts WHERE active AND table='events') FROM events")
s = json.loads(urllib.request.urlopen(U).read())["live"]; lat.sort()
say("sent", sent[0], "in the database (rows, parts)", r, "| wrong answers", bad, "| insert ms median", round(lat[len(lat)//2], 1), "p99", round(lat[int(len(lat)*.99)], 1), "| query ms", sorted(Q)[len(Q)//2], "| writer awake", s["awake_s"], "s of", secs, "s, flushes", len(s["flushes"]))
