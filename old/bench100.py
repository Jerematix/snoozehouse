"""bench100.py MINUTES SPEEDUP: a real day of 100 customers, from outside. Questions arrive as they did at 100 Redshift
Serverless instances (Redset), SPEEDUP times faster; meanwhile rows come in for all 100 without a pause. Checked: every
answer holds all rows acknowledged before it was asked, and at the end each acknowledged batch is there once, whole."""
import json, os, random, sys, threading, time, urllib.request, urllib.error, urllib.parse, collections
MIN, SPEED = float(sys.argv[1]), float(sys.argv[2]); KEY = os.environ["INGEST_KEY"]; ING, POOL = "http://10.10.0.10:8901", os.environ.get("POOL", "http://10.10.0.20:8900")
plan = json.load(open("plan.json")); ONE = 10**12; run = int(time.time()) % 10**6 * 10**5
def call(url, data=None, timeout=300):
    r = urllib.request.urlopen(urllib.request.Request(url, data=data, headers={"x-key": KEY}), timeout=timeout); return r.read().decode(), r.headers
Q = lambda db, sql: call(f"{POOL}/query?db={db}", sql.encode())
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
        try: call(f"{ING}/insert?db={c.n}", b, 20); c.acked += c.rate; c.good.append(i); c.lat.append(time.time() - t1)
        except Exception as e:  # nobody said it is in: not asked for again, it may be there or not
            errs["insert: " + type(e).__name__] += 1; c.unsure.append(i)
        i += 1; time.sleep(max(0, t + 1 - time.time()))
LIGHT = "SELECT toStartOfHour(ts) h, count() c, sum(amount) x FROM events WHERE org={o} AND ts > now() - INTERVAL 3 DAY GROUP BY h"
MID = "SELECT page, count() c, avg(ms) x FROM events WHERE org IN ({o}, {p}, {q}) GROUP BY page"
FULL = "SELECT country, page, count() c, quantile(0.95)(ms) x FROM events GROUP BY country, page"
def ask(due, db, kind):
    c = cs[db]; o = random.randrange(50); sql = {"light": LIGHT, "mid": MID, "full": FULL}[kind].format(o=o, p=(o + 7) % 50, q=(o + 19) % 50)
    lo = base[db] + c.acked; t = time.time()
    try: a, h = Q(db, f"SELECT count(), sum(c), round(sum(x), 2), (SELECT count() FROM events) FROM ({sql})")
    except Exception as e: errs["query: " + (e.read().decode()[:200] if isinstance(e, urllib.error.HTTPError) else repr(e))] += 1; return
    done = time.time(); g, n, _, all_ = a.split("\t"); all_ = int(all_); hi = base[db] + c.sent
    if not lo <= all_ <= hi or (kind == "full" and not lo <= int(n) <= hi): bad.append((db, kind, lo, all_, hi, n))
    res.append({"db": db, "kind": kind, "at": due - T0, "s": done - due} | json.loads(h["X-Forkdb"]))
print("defining and counting", flush=True); base = {}
for n in plan: call(f"{ING}/db?db={n}", b"org UInt32\nts DateTime\nuser UInt64\ncountry LowCardinality(String)\npage LowCardinality(String)\nms UInt32\namount Decimal(10, 2)")
cold = []
for n in plan:
    t = time.time(); a, h = Q(n, "SELECT count() FROM events"); base[n] = int(a); cold.append(time.time() - t)
print("each of the 100 opened in turn, first answer: p50", sorted(cold)[50], "p99", sorted(cold)[98], "max", max(cold), "| rows", sum(base.values()), flush=True)
top = {}; tr = [l.split() for l in open("trace.tsv")]
for s, k, x, mb in tr: top[k] = max(top.get(k, 1), float(mb))
kind = lambda k, mb: "light" if float(mb) < .02 * top[k] else "mid" if float(mb) < .3 * top[k] else "full"
off = float(os.environ.get("FROM_HOUR", 0)) * 3600; todo = [(T0 + (float(s) - off) / SPEED, f"c{int(k):03}", kind(k, mb)) for s, k, x, mb in tr if 0 <= (float(s) - off) / SPEED < MIN * 60 - 5]
print(len(todo), "questions to", len({x[1] for x in todo}), "databases", collections.Counter(x[2] for x in todo), "| rows/s", sum(c.rate for c in cs.values()), flush=True)
T0 = time.time() + 5; END = T0 + MIN * 60; todo = [(T0 + (float(s) - off) / SPEED, f"c{int(k):03}", kind(k, mb)) for s, k, x, mb in tr if 0 <= (float(s) - off) / SPEED < MIN * 60 - 5]
th = [threading.Thread(target=ingest, args=(c, k)) for k, c in enumerate(cs.values())]; [t.start() for t in th]; samples = []
def watch():
    while time.time() < END:
        time.sleep(5)
        try: i, p = json.loads(call(ING + "/stats")[0]), json.loads(call(POOL + "/")[0]); samples.append({"at": time.time() - T0, "rss": i["rss"], "cpu_s": i["cpu_s"], "syncs": i["syncs"], "waiting": sum(d["bytes"] for d in i["dbs"].values()), "pool": p})
        except Exception as e: errs["stats: " + type(e).__name__] += 1
threading.Thread(target=watch, daemon=True).start()
P = lambda v, p: round(sorted(v)[min(len(v) - 1, int(len(v) * p))], 3) if v else None
def say():
    L = [x for c in cs.values() for x in c.lat]; print(f"{(time.time() - T0) / 60:.1f} min | asked {len(res)} p50 {P([r['s'] for r in res], .5)} p95 {P([r['s'] for r in res], .95)} p99 {P([r['s'] for r in res], .99)} max {P([r['s'] for r in res], 1)} | opened {sum(not r['warm'] for r in res)} | wrong {len(bad)} | rows {sum(c.acked for c in cs.values())} insert p50 {P(L, .5)} p99 {P(L, .99)} | {dict(errs)} | {json.dumps(samples[-1]['pool']['count']) if samples else ''}", flush=True)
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
