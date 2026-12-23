"build.py KIND CPUS MEMORY: make an engine of that size and park one on every worker"
from engine import *
kind, cpus, mem = sys.argv[1:4]
net = json.load(open("forkdb.json"))["net"]; img = [l.split()[0] for l in vx("disk", "list").splitlines() if " ch-image " in l][0]
for l in vx("machine", "list").splitlines()[1:]:
    if l.split()[1] in ("parked-" + kind, "parked" if kind == "L" else ""): Machine(l.split()[0]).drop()
print("engine cold start ms", Engine.build(net, img, cpus, mem, kind), "parked, first fork per worker ms", Engine(kind).park())
