"speed.py: is a query in a fork as fast as in the original, on its own worker and on another one"
from forkdb import *
f = json.load(open("forkdb.json")); db = ForkDB(f["writer"], f["net"]); w = db.w
SCAN = "SELECT country, page, count() c, sum(amount) s, avg(ms) a FROM events GROUP BY country, page FORMAT Null"
HEAVY = "SELECT country, uniqExact(user), quantileExact(0.95)(ms), sum(amount) FROM events GROUP BY country FORMAT Null"
def run(m, sql): t = time.time(); m.q(sql); return ms(t)
def show(n, m, **x): print(n, json.dumps(x | {"scan_ms": [run(m, SCAN) for _ in range(4)], "heavy_ms": [run(m, HEAVY) for _ in range(4)]}), flush=True)
if json.loads(vx("machine", "get", w.id, "--json"))["phase"] != "running": vx("machine", "wake", w.id, "--wait")
w.ready(); w.sh("sync; echo 3 > /proc/sys/vm/drop_caches"); show("writer", w)
db.point, x = db.snapshot(w, "db"); print("snapshot", x, flush=True)
t = time.time(); vx("machine", "hibernate", w.id, "--wait"); print("hibernate_ms", ms(t), flush=True)
for on in ("w0", "w1", "w1", "w2"):
    m, x = db.fork(on=on)
    try: show("fork " + on, m, **x)
    finally: m.drop()
t = time.time(); vx("machine", "wake", w.id, "--wait"); w.ready(); print("wake_ms", ms(t)); show("writer again", w)
