"build.py: once per cluster: the network, the ClickHouse image and an engine of each size, noted at the gate"
import sys; from vm import *
threading.Thread(target=follow_api, daemon=True).start(); kept = json.loads(gate("/kv")[0]); e = json.loads(gate("/beat?who=build&addr=none&cores=0&leaving=true", b"")[0])["epoch"]
net = next((n["id"] for n in listed("network") if n["name"] == "ch"), None) or made("network", "create", "--name", "ch")
img = next((d["id"] for d in listed("disk") if d.get("name") == "ch-image"), None) or made("disk", "from-image", "docker.io/clickhouse/clickhouse-server:25.8", "--name", "ch-image", "--architecture", "x86-64"); vx("disk", "wait", img, timeout=600)
if "blank" not in kept:  # an empty file system all databases start as a copy of
    b = made("disk", "create", "120G", "--name", "blank"); vx("disk", "wait", b, timeout=60); gate(f"/kv/blank?epoch={e}", b.encode(), "PUT"); print("blank disk", b, flush=True)
for k in [k for k in KINDS if "engine-" + k not in kept or "again" in sys.argv]: t = time.time(); d = Engine.build(net, img, k); gate(f"/kv/engine-{k}?epoch={e}", json.dumps(d).encode(), "PUT"); print("engine", k, ms(t), "ms", flush=True)
