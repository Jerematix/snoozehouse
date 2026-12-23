"scan.py DB [ROUNDS]: the same plain SQL over 1, 2 and 3 workers, right after the forks started and once more"
import statistics as st; from engine import *
QS = {"sum": "SELECT sum(amount), avg(ms), max(user) FROM events",
      "group": "SELECT country, page, count(), sum(amount), round(avg(ms), 6) FROM events GROUP BY country, page ORDER BY country, page",
      "top": "SELECT user, count(), sum(amount) s, max(ts) FROM events GROUP BY user ORDER BY s DESC, user LIMIT 10"}
if __name__ == "__main__":
    e = Engine(); db = Database(e, sys.argv[1]); want, R = {}, {}
    for rnd in range(int(sys.argv[2]) if len(sys.argv) > 2 else 3):
        for k in (1, 2, 3):
            for n, q in QS.items():
                with db.team(k) as T: t = time.time(); a = T.q(q); cold = ms(t); t = time.time(); b = T.q(q); hot = ms(t); up = T.ready_ms
                assert a == b == want.setdefault(n, a), f"{n} differs over {k}"
                R.setdefault(f"{n}-{k}", []).append((up, cold, hot)); print(rnd, n, "workers", k, "ready", up, "first", cold, "again", hot, "same answer", flush=True)
    json.dump({"rows": db.d["rows"], "ms": R}, open(os.path.expanduser("~/scan.json"), "w"))
    for x, v in R.items(): print(x, "ready/first/again ms, median", [st.median(z) for z in zip(*v)])
