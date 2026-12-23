"try.py: two customers, from the outside: what works and what must not"
import json, os, sys, time, urllib.request, urllib.error
G, KEY = os.environ.get("GATE", "http://10.10.0.5:8901"), os.environ["INGEST_KEY"]; n = str(int(time.time()) % 100000)
def ask(path, body=b"", key=KEY, **h):
    try: r = urllib.request.urlopen(urllib.request.Request(G + path, data=body, headers={"x-key": key} | h), timeout=200); return r.status, r.read().decode().strip(), json.loads(r.headers.get("x-forkdb") or "{}")
    except urllib.error.HTTPError as e: return e.code, e.read().decode().strip()[:300], {}
S = b"org UInt32\nts DateTime\nname LowCardinality(String)\nv Float64\nORDER BY org, ts"
a, b = "a" + n, "b" + n; ta, tb = ask(f"/customer?db={a}", S)[1], ask(f"/customer?db={b}", S)[1]
row = lambda k, s: "\n".join('{"org":%d,"ts":"2026-12-23 10:00:00","name":"%s","v":1.5}' % (i % 7, s) for i in range(k)).encode()
print("insert with own token", ask("/insert", row(1000, "ours"), ta)[:2], "same batch twice", ask("/insert", row(500, "ours"), ta, **{"x-batch": "one"})[1], ask("/insert", row(500, "ours"), ta, **{"x-batch": "one"})[1], "b", ask("/insert", row(10, "theirs"), tb)[:2])
for i in range(2): t = time.time(); r = ask("/query", b"SELECT count(), sum(v), any(name) FROM events", ta); print("ask", round(time.time() - t, 2), "s", r)
print("b sees", ask("/query", b"SELECT count(), any(name) FROM events", tb)[:2])
print("a's token on b:", ask(f"/query?db={b}", b"SELECT 1", ta)[:2]); print("wrong token:", ask("/query", b"SELECT 1", ta[:-1] + "x")[:2]); print("a's token on the house:", [ask(p, b"", ta)[0] for p in ("/kv", "/stats", f"/customer?db=x{n}", f"/commit?db={a}&upto=1", f"/delta?db={b}")])
for q in ("DROP TABLE events", "INSERT INTO events VALUES (1, now(), 'x', 1)", "SHOW CREATE TABLE events", "SELECT * FROM url('http://10.10.0.5:8901/health', 'LineAsString') SETTINGS http_connection_timeout=2, http_max_tries=1", "SELECT * FROM file('/etc/passwd', 'LineAsString') LIMIT 1", "SELECT nonsense FROM events", "SET readonly=0"): t = time.time(); r = ask("/query", q.encode(), ta); print(q[:40], "->", r[0], r[1][:230].replace("\n", " "), round(time.time() - t, 1), "s")
