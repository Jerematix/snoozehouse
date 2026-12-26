"""On a worker, after scale.py fill. Two disposable views of one *committed*
disk version. No gate delta, publish or archive write. Never plug the source.
"""
import json
import os
import time

from vm import Database, Engine, copy, gate, ms, plug, vx


def branch(engine, db, frozen, write):
    t = time.time()
    m = engine.fork(os.environ["ME"], "q")
    disk = None
    try:
        m.ready()
        fork_ms = ms(t)
        t = time.time()
        disk = copy(frozen, db.name+"-q")
        copy_ms = ms(t)
        t = time.time()
        plug(m, disk, db.tables())
        m.q("SYSTEM STOP MERGES events")
        attach_ms = ms(t)
        db.check(m, db.d)
        if write:
            m.q("INSERT INTO events VALUES (1000, 1797984000, 42, 'XX', '/private', 0, 42)")
            m.sh("sync")
        rows, markers = map(int, m.q("SELECT (SELECT count() FROM events), count() "
                                     "FROM events WHERE org=1000 AND page='/private'").split())
        if rows != int(db.d["rows"])+int(write) or markers != int(write):
            raise RuntimeError("unexpected row count or marker")
        return {"fork_and_ready_ms":fork_ms,"disk_copy_ms":copy_ms,"attach_ms":attach_ms,
                "rows":rows,"private_rows":markers}
    finally:
        # Machine.drop removes attached copies. If plug failed, clean up the loose copy too.
        m.drop()
        if disk: vx("disk","remove",disk,check=False)


def main():
    name = "s0000"
    get = lambda key: json.loads(gate("/kv/"+key)[0])
    meta = get("db-"+name)
    frozen = meta["version"]
    if not frozen or int(meta["rows"]) != 1_000_000_000 or meta["upto"]:
        raise RuntimeError("expected the untouched billion-row seed")
    db = Database(name,get("customer-"+name),meta,None,None)
    engine = Engine("L", get("engine-L"))
    a = branch(engine,db,frozen,True)
    b = branch(engine,db,frozen,False)
    if get("db-"+name)["version"] != frozen: raise RuntimeError("source changed")
    print(json.dumps({"db":name,"seed_rows":int(meta["rows"]),"active_part_bytes":meta["seed_bytes"],
                      "private_fork":a,"fresh_view":b,"same_committed_version":True},indent=2))


if __name__=="__main__": main()
