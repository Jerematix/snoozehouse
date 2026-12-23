"report.py RESULT: the figures of a bench100 run"
import json, sys
r = json.load(open(sys.argv[1])); A = r["asked"]; S = r["samples"]
p = lambda v, q: round(sorted(v)[min(len(v) - 1, int(len(v) * q))], 3)
print("asked", len(A), "wrong", len(r["wrong"]), "errors", r["errors"], "acknowledged", r["acknowledged"], "rows", r["rows"], "lost", r["lost"], "doubled", r["doubled"], "torn", r["torn"], "insert s", r["insert_ms"])
for n, f in [("all", lambda q: 1), ("warm", lambda q: q["warm"]), ("opened", lambda q: not q["warm"])] + [(k, lambda q, k=k: q["kind"] == k) for k in ("light", "mid", "full")]:
    v = [q["s"] for q in A if f(q)]; print(f"{n:7}", len(v), *(p(v, x) for x in (.5, .95, .99, 1)))
o = [q["open_ms"] for q in A if not q["warm"]]; print("open_ms", *(p(o, x) for x in (.5, .95, 1)))
a, b = S[0], S[-1]; T = b["at"] - a["at"]; h = lambda x: x["pool"]["host"]
up = [i for i in range(1, len(S)) if S[i]["cpu_s"] >= S[i - 1]["cpu_s"]]; cpu = sum(S[i]["cpu_s"] - S[i - 1]["cpu_s"] for i in up) / sum(S[i]["at"] - S[i - 1]["at"] for i in up)
print("ingester cores", round(cpu, 3), "ram MB", max(x["rss"] for x in S) >> 20, "waiting MB max", max(x["waiting"] for x in S) >> 20, "syncs", b["syncs"])
m = [sum(map(len, x["pool"].get("warm", {}).values())) for x in S]; W = [len(x["pool"].get("machines", {})) for x in S]
print("machines warm mean", round(sum(m) / len(m), 1), "max", max(m), "| workers mean", round(sum(W) / len(W), 2), "max", max(W), "over time", "".join(map(str, W)), "| ram MB max", {w: max(x["pool"]["hosts"][w]["used_mb"] for x in S if w in x["pool"]["hosts"]) for w in sorted({w for x in S for w in x["pool"]["hosts"]})}, "\n", b["pool"].get("count"))
B = {}
for q in A: B.setdefault(q["db"], []).append(q["s"])
print({d: (len(v), p(v, .5), p(v, .95)) for d, v in sorted(B.items(), key=lambda x: -len(x[1]))})
v = r.get("opened_in_turn_s"); v and print("opened in turn", *(p(v, x) for x in (.5, .95, .99, 1)))
print("slowest", sorted(A, key=lambda q: -q["s"])[:4])
