"load100.py: a hundred customers, from 200 million rows to 200 thousand, each with rows, a token and a key of their own"
import concurrent.futures as cf, json, os, sys, threading, time, urllib.request
G, KEY = os.environ.get("GATE", "http://10.10.0.5:8901"), os.environ["INGEST_KEY"]; WS = [f"http://10.10.0.{20 + i}:8900" for i in range(4)]
def ask(url, body=None): return urllib.request.urlopen(urllib.request.Request(url, data=body, headers={"x-key": KEY}), timeout=1800).read().decode()
def leader():
    for w in WS:
        try:
            if json.loads(ask(w + "/"))["leading"]: return w
        except OSError: pass
    raise SystemExit("nobody leads")
S = b"org UInt32\nts DateTime\nuser UInt64\ncountry LowCardinality(String)\npage LowCardinality(String)\nms UInt32\namount Decimal(10, 2)\nORDER BY org, ts"
GEN = "INSERT INTO events SELECT number%50, toDateTime('2026-12-22 00:00:00')-intDiv({rows}-number,{per}), cityHash64(number,{s})%2000000, ['DE','AT','CH','FR','US','GB'][1+cityHash64(number,1,{s})%6], concat('/p/',toString(cityHash64(number,2,{s})%300)), cityHash64(number,3,{s})%3000, (cityHash64(number,4,{s})%100000)/100 FROM numbers_mt({a}, {n})"
size = {int(k): float(m) for k, m in (l.split() for l in open("sizes.tsv"))}; order = sorted(range(100), key=lambda k: -size[k]); plan = dict(zip((f"c{k:03}" for k in order), [200_000_000] * 3 + [25_000_000] * 12 + [3_000_000] * 25 + [200_000] * 60)); json.dump(plan, open("plan.json", "w"))
tok = json.load(open("tokens.json")) if os.path.exists("tokens.json") else {}; T = time.time()
for n in plan:
    if n not in tok: tok[n] = ask(f"{G}/customer?db={n}", S).strip()
os.umask(0o077); json.dump(tok, open("tokens.json", "w")); print("100 customers after", round(time.time() - T, 2), "s", flush=True); L = leader(); big = threading.Semaphore(4)
def one(a):
    n, rows = a; t = time.time()
    if ask(f"{G}/query?db={n}", b"SELECT count() FROM events").strip() == str(rows): return
    q = "\n".join(GEN.format(rows=rows, per=max(1, rows // 2_592_000), s=int(n[1:]), a=x, n=min(50_000_000, rows - x)) for x in range(0, rows, 50_000_000))
    with big: ask(f"{L}/load?db={n}&size={'L' if rows >= 3_000_000 else 'S'}", q.encode())
    print(round(time.time() - T), n, rows, round(time.time() - t, 1), "s", flush=True)
with cf.ThreadPoolExecutor(8) as ex: list(ex.map(one, plan.items()))
print("all there after", round(time.time() - T), "s,", sum(plan.values()), "rows")
