"""Estimate request and data-transfer charges from GCS Cloud Monitoring counters.
Run on the operator's machine. No object operations or customer credentials.
Prices in USD, December 2026, https://cloud.google.com/storage/pricing
"""
import argparse
import datetime as dt
import json
import math
from pathlib import Path
import re
import subprocess
import urllib.parse
import urllib.request

METRICS = ("api/request_count","network/received_bytes_count","network/sent_bytes_count")
STANDARD = {"A":.005,"B":.0004,"free":0}
RAPID = {"A":.00113,"B":.0002,"C":.000625,"D":.00002,"free":0}

def operation(method, rapid):
    if method in ("DeleteObject","DeleteBucket"): return "free"
    if rapid:
        if method == "BidiReadObject.Open": return "B"
        if method in ("BidiWriteObject","WriteObjectData","AppendObject","WriteToOpenObject"): return "C"
        if method in ("BidiReadObject","ReadObjectData","ReadFromOpenObject"): return "D"
    if method.startswith(("Get","Read","OpenRead")): return "B"
    # Includes PUT and LIST. Charge the more expensive rate for unknown methods.
    return "A"

def estimate(data):
    out={}
    for bucket in ("pool","customers","setup"):
        rapid = bucket=="pool"
        rates = RAPID if rapid else STANDARD
        methods = data[METRICS[0]].get(bucket,{})
        counts = {k:0 for k in rates}
        for name,n in methods.items(): counts[operation(name,rapid)] += n
        writes,reads = [sum(data[key].get(bucket,{}).values()) / (1<<30) for key in METRICS[1:]]
        ops = sum(counts[k]*price/1000 for k,price in rates.items())
        io = writes*.0032 + reads*.0006 if rapid else 0
        out[bucket]={"counts":counts,"in_GiB":round(writes,3),"out_GiB":round(reads,3),
                     "ops_USD":round(ops,5),"transfer_USD":round(io,5),
                     "max_rate_USD":round(sum(counts.values())*rates["A"]/1000+io,5)}
    return out

def counters(project, start):
    if not re.fullmatch(r"[a-z][a-z0-9-]{4,28}[a-z0-9]",project): raise ValueError("project id")
    token=subprocess.check_output(["gcloud","auth","print-access-token","--quiet"],text=True).strip()
    end=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")
    result={"start":start,"taken":end}
    for metric in METRICS:
        totals=result[metric]={}
        args={"filter":f'metric.type="storage.googleapis.com/{metric}"',
              "interval.startTime":start,"interval.endTime":end,"pageSize":100000}
        while True:
            req=urllib.request.Request(f"https://monitoring.googleapis.com/v3/projects/{project}/timeSeries?"+
                                       urllib.parse.urlencode(args), headers={"Authorization":"Bearer "+token})
            with urllib.request.urlopen(req,timeout=30) as resp: body=json.load(resp)
            if body.get("executionErrors") or body.get("unreachable"): raise RuntimeError("partial monitoring response")
            for series in body.get("timeSeries",[]):
                bucket=series["resource"]["labels"].get("bucket_name","")
                if bucket not in {project+"-"+suffix for suffix in ("pool","customers","setup")}: continue
                methods=totals.setdefault(bucket[len(project)+1:],{})
                method=series["metric"]["labels"].get("method","unknown")
                methods[method]=methods.get(method,0)+sum(int(p["value"]["int64Value"]) for p in series["points"])
            if not body.get("nextPageToken"): break
            args["pageToken"]=body["nextPageToken"]
    return result

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--file",type=Path,help="read previously saved counters offline")
    parser.add_argument("--project")
    parser.add_argument("--start",help="UTC time before creating the test buckets, RFC 3339")
    parser.add_argument("--save",type=Path)
    parser.add_argument("--threshold",type=float,help="exit 3 if estimated requests + Rapid I/O reach this many USD")
    args=parser.parse_args()
    if args.threshold is not None and (not math.isfinite(args.threshold) or args.threshold <= 0):
        parser.error("threshold must be a positive number")
    if args.file: data=json.loads(args.file.read_text())
    elif args.project and args.start: data=counters(args.project,args.start)
    else: parser.error("provide --file or both --project and --start")
    if args.save: args.save.write_text(json.dumps(data,sort_keys=True,indent=2)+"\n")
    if not data[METRICS[0]].get("pool"): raise SystemExit("No pool data yet. Monitoring lags by several minutes.")
    buckets=estimate(data)
    for name,b in buckets.items(): print(name,b)
    total=sum(b["ops_USD"]+b["transfer_USD"] for b in buckets.values())
    print("GCS requests + Rapid I/O, USD",round(total,4))
    print("All recorded operations at class A + Rapid I/O, USD",round(sum(b["max_rate_USD"] for b in buckets.values()),4))
    print("Delayed estimates only. Excludes storage, compute, networking outside the region, tax and unobserved operations.")

    if args.threshold is not None and total >= args.threshold:
        raise SystemExit(3)

if __name__=="__main__": main()
