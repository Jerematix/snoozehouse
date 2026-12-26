"""One bounded synthetic run. No cloud API credentials on the load generator.
Run 'plan', then 'pilot' and check bucket counters before 'fill'. 'verify' and
'scan' append their measurements separately. The client keeps its own tokens.
"""
import argparse
import concurrent.futures as cf
import json
import os
from pathlib import Path
import random
import time
import urllib.request
import urllib.error

GATE = os.getenv("GATE", "http://10.10.0.5:8901")
SIZES = [1_000_000_000] + [100_000_000]*9 + [20_000_000]*90 + [1_500_000]*900
PLAN = {f"s{i:04}": size for i, size in enumerate(SIZES)}
PILOT = ["s0001", "s0010", *list(PLAN)[100:108]]
ROOT = Path("scale-run")
SCHEMA = b"""org UInt32
ts DateTime
user UInt64
country LowCardinality(String)
page String
ms UInt32
amount UInt64
ORDER BY org, ts"""
# A deterministic key space per customer. Marker rows have org=999, absent in the seed.
def seed(name):
    size, salt = PLAN[name], int(name[1:])
    for start in range(0, size, 40_000_000):
        n = min(size - start, 40_000_000)
        yield (f"INSERT INTO events SELECT number%50, toDateTime(1797984000-intDiv(number*2592000,{size})), "
               f"cityHash64(number,{salt}), ['DE','AT','CH','FR','US','GB'][1+cityHash64(number,1,{salt})%6], "
               f"concat('/p/',toString(cityHash64(number,2,{salt})%300)), cityHash64(number,3,{salt})%3000, "
               f"cityHash64(number,4,{salt})%100000 FROM numbers_mt({start},{n}) "
               "SETTINGS max_threads=3, max_insert_threads=1, min_insert_block_size_rows=4000000, "
               "min_insert_block_size_bytes=268435456")

def request(path, data=None, key=None, at=GATE, **headers):
    auth = key or os.environ["INGEST_KEY"]
    req = urllib.request.Request(at+path, data, headers={"x-key": auth, **headers})
    try:
        with urllib.request.urlopen(req, timeout=1800 if path.startswith("/load?") else 30 if path=="/" else 600) as res:
            return res.read().decode().strip(), json.loads(res.headers.get("x-forkdb", "{}"))
    except urllib.error.HTTPError as ex:
        # Never log SQL, secrets or customer data on failure.
        msg = ex.read().decode(errors="replace").splitlines()
        reason = msg[0][:180] if msg and not any(x in msg[0].lower() for x in ("key","token","secret","password")) else ""
        raise RuntimeError(f"{path} returned {ex.code} {reason}") from None

def leader():
    for i in range(2):
        url = f"http://10.10.0.{20+i}:8900"
        try:
            if json.loads(request("/", at=url)[0]).get("leading"): return url
        except OSError: pass
    raise RuntimeError("no leader")

def tokens(name):
    return (ROOT / (name+".token")).read_text().strip()

def save(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2)+"\n")
    tmp.replace(path)

def load(name):
    # A retry checks the existing version before issuing any new writes.
    t = time.monotonic()
    path = ROOT / (name+".token")
    if not path.exists():
        token = request("/customer?db="+name, SCHEMA)[0]
        if not token.startswith(name+"."): raise ValueError("invalid token")
        path.write_text(token)
    def version():
        try: return json.loads(request("/kv/db-"+name)[0])
        except RuntimeError as err:
            if "returned 404" not in str(err): raise
            return {}
    v = version()
    if not v.get("version"):
        kind = "L" if PLAN[name] >= 50_000_000 else "S"
        request(f"/load?db={name}&size={kind}&bulk=1", "\n".join(seed(name)).encode(), at=leader())
        v = version()
    if int(v["rows"]) != PLAN[name] or not v["parts"] or not v.get("seed_bytes"):
        raise ValueError(f"{name} incomplete seed")
    return {"db":name,"rows":int(v["rows"]),"active_part_bytes":v["seed_bytes"],
            "parts":len(v["parts"]),"seconds":round(time.monotonic()-t,3)}

def query(name, sql):
    t = time.monotonic()
    out, info = request("/query", sql.encode(), tokens(name))
    return {"db":name,"seconds":round(time.monotonic()-t,4), "answer":out, **info}

def marker(name):
    # Idempotent for a rerun against the same gate.
    row = {"org":999,"ts":1797984000,"user":int(name[1:]),"country":"XX","page":"/probe","ms":0,"amount":42}
    request("/insert", json.dumps(row).encode(), tokens(name), **{"x-batch":"scale-marker-v1"})

def verify(name):
    result = query(name, "SELECT (SELECT count() FROM events), count(), any(user) FROM events WHERE org=999")
    if result["answer"] != f"{PLAN[name]+1}\t1\t{int(name[1:])}":
        raise RuntimeError(f"{name} unexpected marker or count")
    return result

def scan():
    name = "s0000"
    sql = "SELECT country, count(), sum(amount), sum(ms) FROM events GROUP BY country ORDER BY country"
    runs = []
    for _ in range(2):
        result = query(name,sql)
        counts = {row[0]: int(row[1]) for row in (r.split("\t") for r in result["answer"].splitlines())}
        if counts.pop("XX",0)!=1 or sum(counts.values()) != PLAN[name]:
            raise ValueError("missing seed or marker")
        runs.append(result)
        print(result, flush=True)
    if runs[0]["answer"] != runs[1]["answer"]: raise ValueError("different results")
    save(ROOT/"scan.json",{"sql":sql, "runs":runs})

def batch(items, fn, jobs, stage, deadline):
    # Submit at most jobs at once. Stop on failure or deadline instead of
    # enqueuing 1,000 writes that keep running while the client is exiting.
    path = ROOT/(stage+".json")
    done = json.loads(path.read_text()) if path.exists() else {}
    names = iter(x for x in items if x not in done)
    with cf.ThreadPoolExecutor(jobs) as pool:
        pending = {}
        while True:
            if (ROOT / "STOP").exists():
                raise RuntimeError("operator stopped the run")
            if time.monotonic() > deadline: raise TimeoutError("test time limit")
            if stage == "loaded" and (sum(v["parts"] for v in done.values()) > 3500
                                     or sum(v["active_part_bytes"] for v in done.values()) > 130 << 30):
                raise RuntimeError("unexpected data volume or part count, check storage counters")
            while len(pending)<jobs and (name:=next(names,None)):
                pending[pool.submit(fn,name)] = name
            if not pending: break
            for future in cf.wait(pending,return_when=cf.FIRST_COMPLETED).done:
                name = pending.pop(future)
                done[name] = future.result()
                if len(done)%10 == 0 or len(done)<=10:
                    print(stage,len(done),name,flush=True)
                save(path,done)
    return done

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=["plan","pilot","fill","verify","scan"])
    parser.add_argument("--jobs",type=int,choices=range(1,9),default=4)
    args = parser.parse_args()
    print(len(PLAN),"databases,",sum(PLAN.values()),"rows. Pilot:",len(PILOT),sum(PLAN[x] for x in PILOT),flush=True)
    if args.phase=="plan": return
    os.umask(0o077)
    ROOT.mkdir(mode=0o700,exist_ok=True)
    deadline=time.monotonic()+1800
    if args.phase=="pilot":
        batch(PILOT,load,args.jobs,"loaded",deadline)
    elif args.phase=="fill":
        if not set(PILOT)<=json.loads((ROOT/"loaded.json").read_text()).keys(): raise RuntimeError("run pilot first")
        # Mix sizes and worker affinities. Start the billion-row load first.
        rest=list(PLAN)[1:]
        random.Random(26).shuffle(rest)
        loaded=batch(["s0000",*rest],load,args.jobs,"loaded",deadline)
        print("active part bytes",sum(x["active_part_bytes"] for x in loaded.values()))
    elif args.phase=="verify":
        if set(PLAN)!=json.loads((ROOT/"loaded.json").read_text()).keys(): raise RuntimeError("fill incomplete")
        url=leader()
        before=json.loads(request("/",at=url)[0])
        start=time.time()
        batch(PLAN,marker,args.jobs,"sent",deadline)
        state=json.loads(request("/",at=url)[0])
        print("all markers sent",len(state["warm"]),"open",len(state["folding"]),"folding",flush=True)
        if not (ROOT/"ingest.json").exists():
            save(ROOT/"ingest.json",{"start":start,"end":time.time(),"open":len(state["warm"]),
                 "open_before":len(before["warm"]),"folding_before":len(before["folding"]),
                 "same_epoch":before["epoch"]==state["epoch"],
                 "opened":state["count"].get("opened",0)-before["count"].get("opened",0),
                 "folds":state["count"].get("folds",0)-before["count"].get("folds",0),
                 "folding":len(state["folding"]),"workers":sorted(state["machines"])})
        names=list(PLAN); random.Random(26).shuffle(names)
        batch(names,verify,args.jobs,"verified",deadline)
    else: scan()

if __name__=="__main__": main()
