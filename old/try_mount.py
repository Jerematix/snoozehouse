"where the time between plug and a mounted disk goes"
from engine import *
e = Engine("S"); db = Database(e, "small"); d = db.d
m = e.fork("w0", "spare", alone=True); m.ready()
t = time.time(); m.sh("true"); print("exec true", ms(t))
W = "python3 -c 1 2>/dev/null; s=$(date +%s%3N); while ! mountpoint -q /data; do sleep .002; done; echo mounted $(date +%s%3N); lsblk -rno NAME,SIZE,MOUNTPOINT | tail -3; dmesg | tail -4"
for own in (False, True):
    m = e.fork("w0", "spare", alone=True); m.ready(); c = copy(d["version"], "small-q"); before = m.sh("ls /sys/block").split()
    w = "while ! mountpoint -q /data; do sleep .002; done; date +%s%3N" if not own else "while :; do for b in $(ls /sys/block | grep -vxE '" + "|".join(before) + "'); do [ -b /dev/$b ] && { date +%s%3N; mount -o noatime /dev/$b /data && date +%s%3N && exit 0; }; done; sleep .002; done"
    with cf.ThreadPoolExecutor(1) as ex:
        f = ex.submit(m.sh, w); time.sleep(1); t = time.time()
        vx("machine", "plug", m.id, "block", "data", c, *([] if own else ["--mount", "/data"])); p = ms(t); r = f.result(timeout=30).split(); a = ms(t)
    print("own mount" if own else "their mount", "plug", p, "guest saw", [int(x) - round(t * 1000) for x in r], "we know", a, m.sh("lsblk -rno NAME,SIZE,FSTYPE,MOUNTPOINT; dmesg | tail -3"), flush=True)
    t = time.time(); [m.q(x) for x in d["tables"]]; print("attach", ms(t), m.q("SELECT count() FROM events"), ms(t)); m.drop()
