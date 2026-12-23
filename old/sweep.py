"sweep.py: remove what an interrupted run left behind; parked engines and databases stay"
from engine import *
keep = {json.load(open(os.path.expanduser("~/" + f)))[k] for f in os.listdir(os.path.expanduser("~")) if f.startswith("db-") for k in ("disk", "version")}
for l in vx("machine", "list").splitlines()[1:]:
    if not l.split()[1].startswith("parked"): Machine(l.split()[0]).drop() if l.split()[1] != "writer" else None; print("removed", l.split()[1])
for l in vx("disk", "list").splitlines()[1:]:
    i, n = l.split()[:2]
    if n.endswith(("-q", "-next", "-version", "-writer")) and i not in keep: vx("disk", "remove", i, check=False)
