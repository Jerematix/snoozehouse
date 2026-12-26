"""Rebuild the film input from the six public reports. No customer credentials."""
import json
import statistics
from pathlib import Path

FILM = Path(__file__).resolve().parents[1]
RUN = FILM.parent / "results" / "scale"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def validate(reports):
    sizes = [1_000_000_000] + [100_000_000] * 9 + [20_000_000] * 90 + [1_500_000] * 900
    names = [f"s{i:04}" for i in range(len(sizes))]
    loaded, sent, verified = (reports[k] for k in ("loaded", "sent", "verified"))
    for data in (loaded, sent, verified):
        require(set(data) == set(names), "incomplete run or unexpected database")
    for i, name in enumerate(names):
        part, view = loaded[name], verified[name]
        require(part["db"] == view["db"] == name, f"wrong customer for {name}")
        require(part["rows"] == sizes[i] and part["parts"] > 0 and part["active_part_bytes"] > 0,
                f"incomplete seed for {name}")
        require(view["answer"] == f"{sizes[i]+1}\t1\t{i}", f"wrong total or marker for {name}")
        require(not view["warm"] and view["rows_fetched"] == 1, f"unexpected replay for {name}")
    times = sorted(view["seconds"] for view in verified.values())
    log = reports["ingest"]
    require(log["end"] > log["start"], "invalid measurement interval")
    require(log["same_epoch"] and len(log["workers"]) == 2, "leader or worker count changed")
    for key in ("open_before", "open", "folding_before", "folding", "opened", "folds"):
        require(log[key] == 0, "customer engine activity during marker delivery")

    fork = reports["fork"]
    require(fork["same_committed_version"] and fork["db"] == names[0] and fork["seed_rows"] == sizes[0]
            and fork["active_part_bytes"] == loaded[names[0]]["active_part_bytes"], "wrong original")
    for key, delta in (("private_fork", 1), ("fresh_view", 0)):
        v = fork[key]
        require(v["rows"] == sizes[0]+delta and v["private_rows"] == delta, f"unexpected {key}")

    scan = reports["scan"]
    cold, repeat = scan["runs"]
    require(cold["db"] == repeat["db"] == names[0] and cold["answer"] == repeat["answer"],
            "inconsistent scan")
    require(not cold["warm"] and repeat["warm"], "expected a cold query and a warm repeat")
    groups = [line.split("\t") for line in cold["answer"].splitlines()]
    require([g[0] for g in groups] == ["AT", "CH", "DE", "FR", "GB", "US", "XX"]
            and groups[-1][1:] == ["1", "42", "0"] and sum(int(g[1]) for g in groups) == sizes[0]+1,
            "unexpected grouping or missing probe")

    def ranks(records):
        order = {name: rank for rank, name in enumerate(records)}
        return [order[name] for name in names]

    return {"median": statistics.median(times), "p95": times[949],
            "rows": sum(sizes), "bytes": sum(v["active_part_bytes"] for v in loaded.values()),
            "workers": len(log["workers"]), "open": log["open"], "delivery_s": round(log["end"]-log["start"],4),
            "sent": ranks(sent),
            "checked": ranks(verified), "fork": fork, "scan": scan}


if __name__ == "__main__":
    reports = {k: json.loads((RUN / (k+".json")).read_text())
               for k in ("loaded", "sent", "verified", "ingest", "scan", "fork")}
    data = validate(reports)
    (FILM / "scale.json").write_text(json.dumps(data, separators=(",", ":"))+"\n")
    print(len(data["checked"]), "verified databases,", data["rows"], "seed rows,", data["bytes"], "bytes")
