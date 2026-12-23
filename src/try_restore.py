"""try_restore.py DB, on a worker with its environment: the database's disks in the cluster are deleted, then it is brought back
from the customer's place in the bucket. Every row counts towards the checksum before and after."""
import sys; from vm import *
n = sys.argv[1]; SUM = "SELECT count(), sum(cityHash64(*)) FROM events"; lead = lambda: next(a for a in (f"http://10.10.0.{20 + i}:8900" for i in range(4)) if leads(a))
def post(url, body=b"", t=1200): return urllib.request.urlopen(urllib.request.Request(url, data=body, headers={"x-key": KEY}), timeout=t).read().decode().strip()
def restore():
    try: return post(f"{L}/restore?db={n}")
    except urllib.error.HTTPError as e: sys.exit("not restored: " + e.read().decode())
def leads(a):
    try: return json.loads(urllib.request.urlopen(urllib.request.Request(a + "/", headers={"x-key": KEY}), timeout=2).read())["leading"]
    except OSError: return False
L = lead(); before = sys.argv[2].replace(",", "\t") if len(sys.argv) > 2 else post(f"{L}/query?db={n}", SUM.encode()); print("before:", before, flush=True); time.sleep(25)  # until no machine has it any more
d = json.loads(json.loads(gate("/kv")[0])["db-" + n])
for k in ("version", "disk"): d.get(k) and print("deleted", k, vx("disk", "remove", d[k], check=False).strip()[:200], flush=True)
print("disks of it left:", [x["name"] for x in listed("disk") if x["id"] in (d["version"], d["disk"])], flush=True)
try: print("a question now:", post(f"{L}/query?db={n}", SUM.encode(), 120))
except Exception as e: print("a question now: fails,", repr(e)[:100], (e.read()[:150] if hasattr(e, "read") else ""), flush=True)
print("restored:", restore(), flush=True); after = post(f"{L}/query?db={n}", SUM.encode()); print("after: ", after, "| the same:", before == after)
