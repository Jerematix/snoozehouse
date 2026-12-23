"""demo.py, on x0: the session shown in the video. Every line it prints is kept with its time in demo.json, nothing is staged.
Part "ask": databases that sleep are asked, rows go in and are asked for at once. Part "power": rows go in without a pause while
somebody takes the power from the gate's VM; afterwards the rows are counted."""
import http.client, json, os, random, sys, threading, time, urllib.request
TOK = json.load(open("tokens.json")); GATE = "10.10.0.5"; log = []; T0 = time.time(); KEY = os.environ["INGEST_KEY"]
def out(kind, **k): k = {"t": round(time.time() - T0, 4), "kind": kind} | k; log.append(k); print(json.dumps(k), flush=True)
def http_(path, body, tok, timeout=60, **h):
    c = http.client.HTTPConnection(GATE, 8901, timeout=1.5); c.connect(); c.sock.settimeout(timeout)
    try:
        c.request("POST", path, body, {"x-key": tok} | h); r = c.getresponse(); b = r.read().decode().strip()
        if r.status != 200: raise OSError(f"{r.status} {b[:200]}")
        return b, r.headers
    finally: c.close()
def stats():
    for i in range(4):
        try: d = json.loads(urllib.request.urlopen(urllib.request.Request(f"http://10.10.0.{20 + i}:8900/", headers={"x-key": KEY}), timeout=2).read())
        except OSError: continue
        if d.get("leading"): return {"machines_open": sum(len(l) for l in d["warm"].values()), "workers": list(d["machines"])}
def ask(db, sql, note=""):
    s = {} if "nostats" in note else stats(); out("ask", db=db, sql=sql, before=s, note=note); t = time.time(); a, h = http_("/query", sql.encode(), TOK[db]); s = time.time() - t; x = json.loads(h["X-Forkdb"]); out("answer", db=db, s=round(s, 4), answer=a, **{"x": x}); return a
def batch(db, n, i):
    ts = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime()); r = random.Random(i)
    return "".join(f'{{"org":{r.randrange(50)},"ts":"{ts}","user":{i},"country":"DE","page":"/p/{r.randrange(300)}","ms":{r.randrange(3000)},"amount":{r.randrange(100000)/100}}}\n' for _ in range(n)).encode()
if sys.argv[1] == "ask":
    out("idle", databases=len(TOK), **stats())
    for db in ("c040", "c005", "c001"): ask(db, "SELECT count() FROM events"); time.sleep(1)
    q = "SELECT country, count() AS visits, round(avg(ms)) AS ms FROM events GROUP BY country ORDER BY visits DESC"
    ask("c005", q); ask("c005", q); time.sleep(1)
    i = 7 * 10**12 + int(time.time()); n0 = int(ask("c005", "SELECT count() FROM events")); t = time.time(); http_("/insert", batch("c005", 1000, i), TOK["c005"], **{"x-batch": str(i)}); out("insert", db="c005", rows=1000, s=round(time.time() - t, 4))
    n1 = int(ask("c005", "SELECT count() FROM events")); out("compare", before=n0, after=n1)
    t = time.time(); http_("/insert", batch("c005", 1000, i), TOK["c005"], **{"x-batch": str(i)}); out("insert again", rows=1000, s=round(time.time() - t, 4)); ask("c005", "SELECT count() FROM events")
    for tok, what in ((TOK["c001"], "another customer's token"), ("c005.wrong", "a wrong token")):
        try: http_("/insert?db=c005", batch("c005", 1, 1), tok); out("door", what=what, answer="open")
        except OSError as e: out("door", what=what, answer=str(e))
    try: http_("/query", b"DROP TABLE events", TOK["c005"])
    except OSError as e: out("door", what="DROP TABLE", answer=str(e)[:120])
    time.sleep(22); out("idle", databases=len(TOK), **stats())
else:
    db = "c030"; n0 = int(ask(db, "SELECT count() FROM events")); base = 8 * 10**12 + int(time.time()) * 100; good = 0; i = 0; stop = time.time() + 120; down = None; tries = 0
    while time.time() < stop:
        t = time.time(); b = batch(db, 500, base + i)
        while True:
            try: http_("/insert", b, TOK[db], 1.5, **{"x-batch": str(base + i)}); good += 1; out("in", batch=i, rows=good * 500, s=round(time.time() - t, 4)); break
            except OSError as e: tries += 1; out("no answer", batch=i, why=str(e)[:60]); time.sleep(.25)
        i += 1; time.sleep(max(0, t + .25 - time.time()))
    n1 = int(ask(db, "SELECT count() FROM events")); g = ask(db, f"SELECT count(), min(c), max(c) FROM (SELECT user, count() c FROM events WHERE user >= {base} GROUP BY user)"); out("check", before=n0, sent=good * 500, after=n1, batches=good, groups=g, tries=tries, whole=n1 == n0 + good * 500)
json.dump(log, open(f"demo-{sys.argv[1]}.json", "w"))
