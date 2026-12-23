"load100.py: a hundred customers' databases, from 200 million rows to 200 thousand, each with rows of its own"
from engine import *
COLS = "org UInt32, ts DateTime, user UInt64, country LowCardinality(String), page LowCardinality(String), ms UInt32, amount Decimal(10,2)"
GEN = "INSERT INTO events SELECT number%50, toDateTime('2026-12-22 00:00:00')-intDiv({rows}-number,{per}), cityHash64(number,{s})%2000000, ['DE','AT','CH','FR','US','GB'][1+cityHash64(number,1,{s})%6], concat('/p/',toString(cityHash64(number,2,{s})%300)), cityHash64(number,3,{s})%3000, (cityHash64(number,4,{s})%100000)/100 FROM numbers_mt({a}, {n})"
size = {}
for l in open(os.path.expanduser("~/sizes.tsv")): k, m = l.split(); size[int(k)] = float(m)
order = sorted(range(100), key=lambda k: -size.get(k, 0)); ROWS = [200_000_000] * 3 + [25_000_000] * 12 + [3_000_000] * 25 + [200_000] * 60
trace = sorted({int(l.split()[1]) for l in open(os.path.expanduser("~/trace.tsv"))} - set(order)); assert not trace, trace
plan = {f"c{k:03}": n for k, n in zip(order, ROWS)}; json.dump(plan, open(os.path.expanduser("~/plan.json"), "w"))
E = {k: Engine(k) for k in ("S", "L")}; todo = [(n, r) for n, r in plan.items() if not os.path.exists(os.path.expanduser(f"~/db-{n}.json")) or not json.load(open(os.path.expanduser(f"~/db-{n}.json")))["version"]]
gate = {w: threading.Semaphore(1) for w in WORKERS}; T = time.time()
def one(a):
    i, (name, rows) = a; w = WORKERS[i % len(WORKERS)]
    with gate[w]:
        db = Database(E["L" if rows >= 3_000_000 else "S"], name, load=False); db.create("40G" if rows > 50_000_000 else "20G", [("events", COLS, "org, ts")]); seed = int(name[1:])
        def work(m):
            for x in range(0, rows, 50_000_000): m.q(GEN.format(rows=rows, per=max(1, rows // 2_592_000), s=seed, a=x, n=min(50_000_000, rows - x)))
            while int(m.q("SELECT count() FROM system.merges")): time.sleep(.2)
        r = db.write(work, w); print(round(time.time() - T), name, w, rows, r["awake_ms"], "ms", flush=True)
with cf.ThreadPoolExecutor(12) as ex: list(ex.map(one, enumerate(todo)))
print("all there after", round(time.time() - T), "s", sum(plan.values()), "rows")
