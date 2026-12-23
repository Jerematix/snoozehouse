"what a fork costs step by step, small engine, with and without a network of its own; and from a spare that already runs"
from engine import *
e = Engine("S"); db = Database(e, "small"); d = db.d
for alone in (False, True):
    for _ in range(3):
        t = time.time(); m = e.fork("w0", "spare", alone=alone); a = ms(t); t1 = time.time(); m.ready(); b = ms(t1)
        time.sleep(1); t = time.time(); c = copy(d["version"], "small-q"); x = ms(t); e.plug(m, c, d["tables"], t); n = m.q("SELECT count() FROM events"); y = ms(t)
        print("alone" if alone else "open", "fork", a, "answers", b, "| from spare: copy", x, m.steps, "answer after", y, "rows", n, d.get("rows"), flush=True)
        if _ == 0: print("  reaches the ingester:", m.sh("timeout 3 bash -c 'echo > /dev/tcp/10.10.0.10/8901' 2>&1 && echo yes || echo no").strip()[-60:], "ram MB", m.sh("ps -o rss= -C clickhouse-serv,clickhouse,clickhouse-server | sort -n | tail -1; free -m | sed -n 2p").split("\n"))
        m.drop()
