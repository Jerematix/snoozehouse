"slim.py: how small can the sleeping database be, and does a second fork on a worker share what the first brought"
from forkdb import *
f = json.load(open("forkdb.json")); db = ForkDB(f["writer"], f["net"]); w = db.w
def held(p): return json.loads(vx("point", "get", p, "--json"))
if json.loads(vx("machine", "get", w.id, "--json"))["phase"] != "running": vx("machine", "wake", w.id, "--wait")
w.ready()
for pause, compact in ((0, 0), (5, 1), (15, 1)):
    w.q("SELECT country, uniqExact(user) FROM events GROUP BY country FORMAT Null")
    [w.q(x) for x in TIDY]; w.sh("sync; echo 3 > /proc/sys/vm/drop_caches" + ("; echo 1 > /proc/sys/vm/compact_memory" if compact else "")); time.sleep(pause)
    free = w.sh("free -m | awk 'NR==2{print $3,$4,$6}'").strip(); db.point, x = db.snapshot(w, "db", tidy=False)
    a, y = db.fork(on="w1"); b, z = db.fork(on="w1"); print("pause", pause, "used/free/cache MB", free, x, "first", y, "second on the same worker", z, flush=True); a.drop(); b.drop()
print(json.dumps(held(db.point["id"]))[:1500])
