"bench.py OUT [FORKS...]: does the design work, are the answers right, how long does each step take"
import sys, statistics as st; from forkdb import *
out, ks = sys.argv[1], [int(x) for x in sys.argv[2:]] or [1, 2]; f = json.load(open("forkdb.json")); db = ForkDB(f["writer"], f["net"]); R = {"setup": f, "cpus": None}; T = lambda fn: (lambda t: (fn(), ms(t)))(time.time())
def say(k, v): R[k] = v; print(k, json.dumps(v, ensure_ascii=False), flush=True); json.dump(R, open(out, "w"), indent=1, ensure_ascii=False)
HEAVY = "SELECT country, page, count() c, uniqExact(user) u, sum(amount) s, round(avg(ms), 6) a FROM events GROUP BY country, page ORDER BY country, page"
MAP = "SELECT country, page, countState() c, uniqExactState(user) u, sumState(amount) s, avgState(ms) a FROM events WHERE {part} GROUP BY country, page"
RED = "SELECT country, page, countMerge(c), uniqExactMerge(u), sumMerge(s), round(avgMerge(a), 6) FROM {states} GROUP BY country, page ORDER BY country, page"
BATCH = "INSERT INTO events SELECT {o}, toDateTime('2027-01-01')+number, number, 'DE', '/new', 1, 1 FROM numbers({n})"
NEW = "SELECT org, count() FROM events WHERE org>=900 GROUP BY org ORDER BY org"
phase = lambda: json.loads(vx("machine", "get", db.w.id, "--json"))["phase"]
used = "awk '/MemTotal/{t=$2}/MemFree/{f=$2}END{printf \"%d\",(t-f)/1024}' /proc/meminfo"; rss = "awk '/VmRSS/{printf \"%d\",$2/1024}' /proc/$(pgrep -o -f clickhouse-server)/status"
kids = []; w = db.w
try:
    if phase() != "running": vx("machine", "wake", w.id, "--wait")
    w.ready(); w.q("DELETE FROM events WHERE org>=900", mutations_sync=2, lightweight_deletes_sync=2)
    ref, a = T(lambda: w.q(HEAVY)); _, b = T(lambda: w.q(HEAVY)); hot = [int(w.sh(used)), int(w.sh(rss))]; [w.q(x) for x in TIDY]; w.sh("sync; echo 3 > /proc/sys/vm/drop_caches"); say("writer", {"heavy_ms": [a, b], "machine_mb_hot": hot[0], "server_mb_hot": hot[1], "machine_mb_tidy": int(w.sh(used)), "server_mb_tidy": int(w.sh(rss))})
    say("batch1", db.write(BATCH.format(o=901, n=1000), awake=True)); say("writer_phase", phase())
    q1, x = db.fork(); kids.append(q1); r, a = T(lambda: q1.q(HEAVY)); r2, b = T(lambda: q1.q(HEAVY)); old = "org<900"
    want = q1.q(NEW); say("fork", x | {"heavy_ms": [a, b], "sees": want, "writer": phase()})
    ref = r; say("batch2", db.write(BATCH.format(o=902, n=2000))); q2, x = db.fork(); kids.append(q2)
    say("fresh", x | {"new_fork_sees": q2.q(NEW).split("\n"), "old_fork_sees": q1.q(NEW).split("\n"), "writer": phase()}); [k.drop() for k in kids]; kids.clear()
    want = None
    for k in ks:
        t = time.time(); fs = db.forks(k); ready = ms(t); kids += [m for m, _ in fs]
        got, a = T(lambda: db.spread([m for m, _ in fs], MAP, RED)); got2, b = T(lambda: db.spread([m for m, _ in fs], MAP, RED)); plain, c = T(lambda: fs[0][0].q(HEAVY))
        say(f"spread{k}", {"forks_ready_ms": ready, "query_ms": [a, b], "same_as_one_machine": got == plain and got2 == plain, "rows": len(plain.split("\n")), "one_machine_warm_ms": c}); [m.drop() for m in kids]; kids.clear()
    # an analysis kept as a snapshot: per user totals, expensive to make, small to keep
    PREP = "CREATE TABLE per_user ENGINE=Memory AS SELECT user, any(country) country, count() c, sum(amount) s, max(ts) last FROM events GROUP BY user"
    ask = lambda c, src: f"SELECT count(), sum(s), max(c) FROM {src} WHERE country='{c}'"; SUB = "(SELECT user, any(country) country, count() c, sum(amount) s, max(ts) last FROM events GROUP BY user)"
    m, x = db.fork(); kids.append(m); _, prep = T(lambda: m.q(PREP)); keep, y = db.snapshot(m, "analysis"); size = m.q("SELECT formatReadableSize(total_bytes) FROM system.tables WHERE name='per_user'"); m.drop(); kids.clear()
    cold, x1 = db.fork(); kids.append(cold); ca, ct = T(lambda: cold.q(ask("DE", SUB))); t = time.time(); warm = db.forks(4, keep); fan = ms(t); kids += [m for m, _ in warm]
    with cf.ThreadPoolExecutor(4) as ex: an = list(ex.map(lambda z: T(lambda: z[0][0].q(ask(z[1], "per_user"))), zip(warm, ["DE", "AT", "CH", "FR"])))
    say("analysis", {"prepare_ms": prep, "kept": y, "table": size, "follow_up_cold_ms": ct, "fork_cold": x1, "four_forks_ready_ms": fan, "follow_up_warm_ms": [t for _, t in an], "same": an[0][0] == ca}); vx("point", "remove", keep["id"], check=False)
    say("writer_at_end", phase())
finally: [k.drop() for k in kids]
