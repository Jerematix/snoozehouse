"""Read a captured gcp/record.sh stream locally. Does not contact a cluster."""
import argparse
import json
from pathlib import Path
import re
import time

BASE = Path(__file__).resolve().parents[1]
RESULTS = BASE / "results/proof"
EVENTS = ("start seed asleep send ack still_asleep query answer attached retired "
          "query answer attached verified").split()


def require(condition, description):
    if not condition:
        raise ValueError(description)


def validate(events):
    require([e["event"] for e in events] == EVENTS, "missing or reordered events")
    ticks = [e["ms"] for e in events]
    require(ticks == sorted(ticks) and ticks[0] >= 0, "time went backwards")
    _, seed, idle, sent, ack, still, q1, a1, m1, retired, q2, a2, m2, end = events
    marker = sent["marker"]
    require(marker == ack["marker"] == end["marker"] and 100000 <= marker <= 999999, "marker changed")
    require(seed["rows"] == 1_500_000, "unexpected seed")
    require(idle["attached"] == still["attached"] == retired["attached"] == 0, "disk still attached")
    require(idle["epoch"] == still["epoch"] and idle["workers"] == still["workers"], "leadership changed")
    require(q1["sql"] == q2["sql"] ==
            "SELECT count(), countIf(org=999), anyIf(user, org=999) FROM events", "unexpected SQL")
    require(re.fullmatch(r"pnt_[a-z0-9]+", seed["point"]), "missing capture point")
    require(re.fullmatch(r"dsk_[a-z0-9]+", seed["version"]), "missing disk version")
    require(m1["machine"] == retired["machine"] != m2["machine"], "VM did not change")
    require(m1["disk"] == retired["disk"] != m2["disk"], "disk copy did not change")
    require(retired["ms"] - a1["ms"] >= 15000, "idle interval missing")
    require(seed["version"] == retired["version"] == end["version"], "original changed")
    for q, a, m in ((q1, a1, m1), (q2, a2, m2)):
        require(re.fullmatch(r"mch_[a-z0-9]+", m["machine"]), "missing VM id")
        require(re.fullmatch(r"dsk_[a-z0-9]+", m["disk"]), "missing disk id")
        require(m["on"] in idle["workers"], "worker outside the original pool")
        require(0 < a["total_ms"] <= a["ms"] - q["ms"] + 2, "invalid query time")
        require(a["tsv"] == f'{seed["rows"]+1}\t1\t{marker}', "incorrect query result")
        require(a["rows_fetched"] == 1 and a["warm"] is False, "expected cold replay")
        require(m["on"] == a["worker"] and m["disk"] != seed["version"], "wrong mount")
        require(m["phase"].lower() == "running", "VM was not running")
    return events


def read(path):
    return validate([json.loads(line) for line in path.read_text().splitlines()])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path, nargs="?", default=RESULTS / "cluster.ndjson")
    parser.add_argument("--speed", type=float, default=1)
    parser.add_argument("--check", action="store_true", help="validate without waiting")
    parser.add_argument("--film", action="store_true", help="rebuild film/trace.json")
    args = parser.parse_args()
    events = read(args.trace)
    if args.film:
        keeper = (RESULTS / "keeper.log").read_text().splitlines()
        out = {"events": events, "keeper": keeper}
        (BASE / "film/trace.json").write_text(json.dumps(out, indent=2)+"\n")
    if args.check or args.film:
        print("PASS   Same marker and disk version, two distinct Virtax machines and disk copies.")
        return
    if not 0 < args.speed <= 100:
        parser.error("speed must be positive and at most 100")
    print(f"Recorded Virtax run  /  {events[0]['utc']}  /  {args.speed:g}x")
    start = time.monotonic()
    for e in events:
        time.sleep(max(0, start + e["ms"] / (1000 * args.speed) - time.monotonic()))
        fields = "  ".join(f"{k}={v}" for k, v in e.items() if k not in ("ms", "event"))
        print(f'{e["ms"]/1000:6.2f}s  {e["event"]:13}  {fields}', flush=True)


if __name__ == "__main__":
    main()
