"park.py: after a worker was restarted, park the engines it had again; the points themselves are in the pool"
from engine import *
for l in vx("machine", "list").splitlines()[1:]:
    if " parked" in l: Machine(l.split()[0]).drop()
for k in ("L", "S"): print(k, Engine(k).park())
