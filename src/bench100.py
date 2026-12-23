"""bench100.py MINUTES SPEEDUP: a real day of 100 customers, from outside. Questions arrive as they did at 100 Redshift
Serverless instances (Redset), SPEEDUP times faster; meanwhile rows come in for all 100 without a pause. Checked: every
answer holds all rows acknowledged before it was asked, and at the end each acknowledged batch is there once, whole."""
import http.client, json, os, random, socket, sys, threading, time, urllib.request, urllib.error, urllib.parse, collections
MIN, SPEED = float(sys.argv[1]), float(sys.argv[2]); KEY = os.environ["INGEST_KEY"]; ING, WS = "http://10.10.0.5:8901", [f"http://10.10.0.{20 + i}:8900" for i in range(4)]; TOK = json.load(open("tokens.json"))
plan = json.load(open("plan.json")); ONE = 10**12; run = int(time.time()) % 10**6 * 10**5
def call(url, data=None, timeout=300, key=KEY, **h):
    r = urllib.request.urlopen(urllib.request.Request(url, data=data, headers={"x-key": key} | h), timeout=timeout); return r.read().decode(), r.headers
def Q(db, sql):
    "as the customer, who has nothing but a token. Whoever does not pick up within 3 s, or falls silent, is given up on"
    c = http.client.HTTPConnection("10.10.0.5", 8901, timeout=3); c.connect(); c.sock.settimeout(300); c.sock.setsockopt(socket.SOL_SOCKET, socket.SO_KEEPALIVE, 1)
    for o, v in ((socket.TCP_KEEPIDLE, 2), (socket.TCP_KEEPINTVL, 2), (socket.TCP_KEEPCNT, 3)): c.sock.setsockopt(socket.IPPROTO_TCP, o, v)
    try:
        c.request("POST", "/query", sql.encode(), {"x-key": TOK[db]}); r = c.getresponse(); b = r.read().decode()
        if r.status != 200: raise RuntimeError(f"{r.status} {b[:200]}")
        return b, r.headers
    finally: c.close()
RATE = {200_000_000: 5000, 25_000_000: 1000, 3_000_000: 500, 200_000: 100}
class C:
    def __init__(s, n): s.n, s.rate, s.acked, s.sent, s.good, s.unsure, s.lat = n, RATE[plan[n]], 0, 0, [], [], []
cs = {n: C(n) for n in plan}; res, bad, errs = [], [], collections.Counter(); T0 = time.time() + 5; END = T0 + MIN * 60
def rows(c, i):
    r = random.Random(i); ts = time.strftime("%Y-%m-%d %H:%M:%S", time.gmtime())
    return "".join([f'{{"org":{r.randrange(50)},"ts":"{ts}","user":{i},"country":"{r.choice(("DE","AT","CH","FR","US"))}","page":"/p/{r.randrange(300)}","ms":{r.randrange(3000)},"amount":{r.randrange(100000)/100}}}\n' for _ in range(100)]) * (c.rate // 100)
def ingest(c, k):
    time.sleep(max(0, T0 - time.time() + k / 100)); i = ONE + run
    while time.time() < END:
        t = time.time(); b = rows(c, i).encode(); c.sent += c.rate; t1 = time.time()
        while True:  # the same batch under the same name until somebody says it is in: it counts once
            try: call(f"{ING}/insert", b, 5, TOK[c.n], **{"x-batch": str(i)}); c.acked += c.rate; c.good.append(i); c.lat.append(time.time() - t1); break
            except Exception as e:
                errs["insert again: " + (str(e.code) if isinstance(e, urllib.error.HTTPError) else type(e).__name__)] += 1
                if time.time() - t1 > 120: c.unsure.append(i); break
                time.sleep(.2)
        i += 1; time.sleep(max(0, t + 1 - time.time()))
LIGHT = "SELECT toStartOfHour(ts) h, count() c, sum(amount) x FROM events WHERE org={o} AND ts > now() - INTERVAL 3 DAY GROUP BY h"
MID = "SELECT page, count() c, avg(ms) x FROM events WHERE org IN ({o}, {p}, {q}) GROUP BY page"
FULL = "SELECT country, page, count() c, quantile(0.95)(ms) x FROM events GROUP BY country, page"
def ask(due, db, kind):
    c = cs[db]; o = random.randrange(50); sql = {"light": LIGHT, "mid": MID, "full": FULL}[kind].format(o=o, p=(o + 7) % 50, q=(o + 19) % 50)
    lo = base[db] + c.acked; t = time.time()
    while True:
        try: a, h = Q(db, f"SELECT count(), sum(c), round(sum(x), 2), (SELECT count() FROM events) FROM ({sql})"); break
        except Exception as e:  # nobody there: ask again, as any client does; the clock runs on
            if isinstance(e, OSError) and time.time() - due < 180: errs["asked again"] += 1; time.sleep(.5); continue
            errs["query: " + repr(e)[:200]] += 1; return
    done = time.time(); g, n, _, all_ = a.split("\t"); all_ = int(all_); hi = base[db] + c.sent
    if not lo <= all_ <= hi or (kind == "full" and not lo <= int(n) <= hi): bad.append((db, kind, lo, all_, hi, n))
    res.append({"db": db, "kind": kind, "at": due - T0, "s": done - due} | json.loads(h["X-Forkdb"]))
base = {}
cold = []
for n in plan:
    t = time.time(); a, h = Q(n, "SELECT count() FROM events"); base[n] = int(a); cold.append(time.time() - t)
print("each of the 100 opened in turn, first answer: p50", sorted(cold)[50], "p99", sorted(cold)[98], "max", max(cold), "| rows", sum(base.values()), flush=True)
tr = [l.split() for l in open("day.tsv")]; off = float(os.environ.get("FROM_HOUR", 0)) * 3600
plan_of = lambda: [(T0 + (float(s) - off) / SPEED, db, k) for s, db, k in tr if 0 <= (float(s) - off) / SPEED < MIN * 60 - 5]; todo = plan_of()
print(len(todo), "questions to", len({x[1] for x in todo}), "databases", collections.Counter(x[2] for x in todo), "| rows/s", sum(c.rate for c in cs.values()), flush=True)
T0 = time.time() + 5; END = T0 + MIN * 60; todo = plan_of()
th = [threading.Thread(target=ingest, args=(c, k)) for k, c in enumerate(cs.values())]; [t.start() for t in th]; samples = []
def leading():
    out, all_ = {}, {}
    for k, w in enumerate(WS):
        try: d = json.loads(call(w + "/", timeout=1)[0]); all_[f"w{k}"] = d["host"]; out = d if d["leading"] else out
        except OSError: pass
    return out | {"hosts": all_}
def watch():
    while time.time() < END:
        time.sleep(5)
        try: i, p = json.loads(call(ING + "/stats", timeout=2)[0]), leading(); samples.append({"at": time.time() - T0, "rss": i["rss"], "cpu_s": i["cpu_s"], "syncs": i["syncs"], "waiting": sum(d["bytes"] for d in i["dbs"].values()), "pool": p})
        except Exception as e: errs["stats: " + type(e).__name__] += 1
threading.Thread(target=watch, daemon=True).start()
P = lambda v, p: round(sorted(v)[min(len(v) - 1, int(len(v) * p))], 3) if v else None
def say():
    L = [x for c in cs.values() for x in c.lat]; print(f"{(time.time() - T0) / 60:.1f} min | asked {len(res)} p50 {P([r['s'] for r in res], .5)} p95 {P([r['s'] for r in res], .95)} p99 {P([r['s'] for r in res], .99)} max {P([r['s'] for r in res], 1)} | opened {sum(not r['warm'] for r in res)} | wrong {len(bad)} | rows {sum(c.acked for c in cs.values())} insert p50 {P(L, .5)} p99 {P(L, .99)} | {dict(errs)} | {json.dumps(samples[-1]['pool'].get('count')) if samples else ''} | workers {list(samples[-1]['pool'].get('machines', {})) if samples else ''}", flush=True)
ask_t, nxt = [], T0 + 30
for due, db, k in todo:
    while due > time.time():
        time.sleep(min(.5, max(0, due - time.time())))
        if time.time() > nxt: say(); nxt += 30
    t = threading.Thread(target=ask, args=(due, db, k)); t.start(); ask_t.append(t)
while time.time() < END: time.sleep(1); (time.time() > nxt) and (say(), nxt := nxt + 30)
[t.join() for t in th + ask_t]; say()
print("checking each batch of each database", flush=True); lost = doubled = torn = 0; maybe = 0; late = []
for c in cs.values():
    t = time.time(); got = dict(tuple(map(int, l.split("\t"))) for l in Q(c.n, f"SELECT user, count() FROM events WHERE user >= {ONE + run} GROUP BY user FORMAT TSV")[0].splitlines()); late.append(time.time() - t)
    lost += len(set(c.good) - set(got)); maybe += len(set(got) & set(c.unsure)); torn += sum(0 < v < c.rate for v in got.values()); doubled += sum(v > c.rate for v in got.values()) + len(set(got) - set(c.good) - set(c.unsure))
print("batches acknowledged", sum(len(c.good) for c in cs.values()), "lost", lost, "doubled or unknown", doubled, "torn", torn, "unanswered", sum(len(c.unsure) for c in cs.values()), "of them there", maybe, "| each of the 100 opened in turn: p50", P(late, .5), "max", P(late, 1))
json.dump({"minutes": MIN, "opened_in_turn_s": cold, "speedup": SPEED, "asked": res, "wrong": bad, "errors": errs, "samples": samples, "insert_ms": {p: P([x for c in cs.values() for x in c.lat], p) for p in (.5, .95, .99, 1)}, "acknowledged": sum(len(c.good) for c in cs.values()), "rows": sum(c.acked for c in cs.values()), "lost": lost, "doubled": doubled, "torn": torn}, open(f"result-{time.strftime('%H%M')}.json", "w"))
