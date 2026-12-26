"""One real, isolated marker through two disposable ClickHouse VMs.

Stream the events as NDJSON from a worker. No customer data is needed.
The recorder issues only the customer's INSERT and SELECT after the seed.
It observes lifecycle changes through vx without starting or stopping a VM.
"""
import datetime
import json
import secrets
import time

from scale import SCHEMA, PLAN, leader, request, seed
from vm import listed

BASE = "s0100"
ROWS = PLAN[BASE]
SQL = "SELECT count(), countIf(org=999), anyIf(user, org=999) FROM events"
START = time.monotonic()


def emit(event, **fields):
    elapsed = round((time.monotonic() - START) * 1000)
    print(json.dumps({"ms": elapsed, "event": event, **fields}), flush=True)


def check(valid, error):
    if not valid:
        raise RuntimeError(error)


def trace():
    db = "proof" + secrets.token_hex(3)
    url = leader()
    emit("start", db=db, utc=datetime.datetime.now(datetime.timezone.utc).isoformat())
    token = request("/customer?db=" + db, SCHEMA)[0]
    check(token.startswith(db + "."), "create failed")
    request(f"/load?db={db}&size=S&bulk=1", "\n".join(seed(BASE)).encode(), at=url)
    meta = json.loads(request("/kv/db-" + db)[0])
    check(int(meta["rows"]) == ROWS and not meta["upto"], "unexpected seed")
    version = meta["version"]
    point = json.loads(request("/kv/engine-S")[0])["point"]
    emit("seed", rows=ROWS, version=version, point=point)

    def state():
        current = json.loads(request("/", at=url)[0])
        check(current.get("leading"), "leader changed")
        return current

    def snapshot():
        disks = listed("disk")
        vms = listed("machine")
        check(any(d["id"] == version for d in disks), "committed disk missing")
        copies = {d["id"] for d in disks if d["name"] == db + "-q"}
        attached = [(m, device["disk"]) for m in vms for device in m["shape"]["devices"]
                    if device.get("disk") in copies]
        return copies, vms, attached

    def asleep(stage):
        copies, _, attached = snapshot()
        s = state()
        check(not copies and not attached and not s["warm"].get(db), "already open")
        emit(stage, attached=0, workers=sorted(s["machines"]), epoch=s["epoch"])
        return s

    before = asleep("asleep")
    marker = secrets.randbelow(900000) + 100000
    row = dict(org=999, ts=int(time.time()), user=marker, country="XX", page="/proof", ms=0, amount=42)
    emit("send", marker=marker)
    request("/insert", json.dumps(row).encode(), token, **{"x-batch": "proof-one"})
    emit("ack", marker=marker)
    after = asleep("still_asleep")
    check(before["epoch"] == after["epoch"] and
          before["count"].get("opened", 0) == after["count"].get("opened", 0),
          "another open during the write")

    def read():
        emit("query", sql=SQL)
        answer, info = request("/query", SQL.encode(), token)
        check(answer == f"{ROWS+1}\t1\t{marker}", "bad result")
        check(not info["warm"] and info["rows_fetched"] == 1, "expected cold replay")
        emit("answer", tsv=answer, **{k: info[k] for k in
             ("worker", "warm", "open_ms", "fetch_ms", "rows_fetched", "query_ms", "total_ms")})
        copies, _, attached = snapshot()
        check(len(copies) == len(attached) == 1, "expected one attached private disk")
        machine, disk = attached[0]
        check(machine["on"] == info["worker"] and disk != version, "wrong disk or worker")
        emit("attached", machine=machine["id"], on=machine["on"], phase=machine["phase"],
             disk=disk, name=machine["name"])
        return machine["id"], disk

    first, disk = read()
    deadline = time.monotonic() + 40
    time.sleep(14)
    while time.monotonic() < deadline:
        copies, vms, attached = snapshot()
        if not copies and not attached and all(m["id"] != first for m in vms):
            check(not state()["warm"].get(db), "worker still holds a reference")
            emit("retired", machine=first, disk=disk, version=version, attached=0)
            break
        time.sleep(.5)
    else:
        raise RuntimeError("idle VM did not retire")

    second, other = read()
    check(second != first and other != disk, "the second query reused the first VM or disk")
    check(json.loads(request("/kv/db-" + db)[0])["version"] == version, "version changed")
    emit("verified", version=version, marker=marker)


if __name__ == "__main__":
    trace()
