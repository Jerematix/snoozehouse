"""Runs on each control VM. Two duties.

The gate has one disk for its log. Whoever finds the gate silent takes it over and starts the gate again; a load balancer sends
everybody to the one of the three that answers. The disk decides: it is a regional one, which Google takes from a dead machine by force, but only ever gives to one for writing. A
gate whose disk is taken away stops at its next write.

Where the gate runs, the keeper also starts and stops the spot workers, by how many processors the questions ask for."""
import concurrent.futures as cf, datetime, http.client, json, math, os, socket, subprocess, sys, threading, time, urllib.error, urllib.request
ME, KEY = socket.gethostname().split(".")[0], os.environ["INGEST_KEY"]; I = int(ME[1:]); DISK = "log"
MIN, MAX, UP_AFTER, DOWN_AFTER = (float(os.environ.get(k, v)) for k, v in (("MIN", 2), ("MAX", 4), ("UP_AFTER", 3), ("DOWN_AFTER", 120)))
META = "http://metadata.google.internal/computeMetadata/v1/"
def get(url, h={}, data=None, t=2): return urllib.request.urlopen(urllib.request.Request(url, headers=h, data=data), timeout=t).read()
def meta(p): return get(META + p, {"Metadata-Flavor": "Google"}).decode()
def say(*a): print(*a, flush=True)
TOK = [None, 0]; ZONE = None
def api(method, path, body=None, wait=True, region=False):
    global ZONE
    ZONE = ZONE or f"projects/{meta('project/project-id')}/zones/{meta('instance/zone').split('/')[-1]}"
    base = ZONE.rsplit("/", 2)[0] + "/regions/" + ZONE.split("/")[-1].rsplit("-", 1)[0] if region else ZONE
    if TOK[1] < time.time() + 120: d = json.loads(meta("instance/service-accounts/default/token")); TOK[:] = [d["access_token"], time.time() + d["expires_in"]]
    r = urllib.request.Request(f"https://compute.googleapis.com/compute/v1/{base}/{path}", method=method, data=json.dumps(body or {}).encode() if method != "GET" else None, headers={"Authorization": "Bearer " + TOK[0], "Content-Type": "application/json"})
    try: d = json.loads(urllib.request.urlopen(r, timeout=20).read())
    except urllib.error.HTTPError as e: raise RuntimeError(f"{method} {path.split('?')[0]}: {e.code} {json.loads(e.read())['error']['message'][:300]}") from None
    end = time.time() + 120
    while wait and d.get("kind") == "compute#operation" and d["status"] != "DONE":
        if time.time() > end: raise RuntimeError(f"{path}: not done in time")
        d = json.loads(urllib.request.urlopen(urllib.request.Request(f"https://compute.googleapis.com/compute/v1/{ZONE}/operations/{d['name']}/wait", method="POST", data=b"", headers={"Authorization": "Bearer " + TOK[0]}), timeout=130).read())
    if d.get("error"): raise RuntimeError(f"{path.split('?')[0]}: {d['error']['errors'][0]['message'][:300]}")
    return d
def healthy():
    "asked one by one: the balancer hands a control VM its own questions back"
    def ok(x):
        try: return get(f"http://10.10.0.{10 + x}:8901/health", t=1) == b"ok\n"
        except OSError: return False
    with cf.ThreadPoolExecutor(3) as ex: return any(ex.map(ok, range(3)))
def sh(c): return subprocess.run(["bash", "-c", c], capture_output=True, text=True)
def here(): return sh("mountpoint -q /log && systemctl is-active -q ingester").returncode == 0
def take_over():
    t = time.time(); d = api("GET", f"disks/{DISK}", region=True); has = [u.split("/")[-1] for u in d.get("users", [])]; say("the gate is silent; its disk is at", has)
    if ME not in has:
        if has and time.time() - datetime.datetime.fromisoformat(d["lastAttachTimestamp"]).timestamp() < 40: return say("somebody has just taken it")
        api("POST", f"instances/{ME}/attachDisk?forceAttach=true", {"source": d["selfLink"].split("/v1/")[1], "deviceName": DISK, "mode": "READ_WRITE"}); say("disk here after", round(time.time() - t, 1), "s")
    # a disk that was taken away and comes back needs a new mount; the old one leads nowhere. And it is never formatted here
    r = sh(f"systemctl stop ingester; while mountpoint -q /log; do umount -l /log || exit 1; done; D=/dev/disk/by-id/google-{DISK}; for i in $(seq 100); do [ -e $D ] && break; sleep .1; done; mkdir -p /log; mount -o noatime $D /log && systemctl start ingester")
    r.returncode and say("cannot start it:", r.stderr[-300:])
    for _ in range(100):
        if healthy(): break
        time.sleep(.1)
    say("the gate is here after", round(time.time() - t, 1), "s, answers:", healthy())
# workers
def workers(): return {i["name"]: i["status"] for i in api("GET", "instances?filter=name%20eq%20w.*&fields=items(name,status)").get("items", [])}
addr = lambda w: f"http://10.10.0.{20 + int(w[1:])}:8900"
def leader(names):
    for w in names:
        try: d = json.loads(get(addr(w) + "/", {"x-key": KEY}, t=2))
        except OSError: continue
        if d.get("leading"): return d
class Scaler:
    def __init__(s): s.high = s.low = None; s.coming, s.going, s.refused = {}, {}, {}; s.look = 0; s.now = {}
    def start(s, w, why):
        t = s.coming[w] = time.time(); say("start", w, why)
        def go():
            try: api("POST", f"instances/{w}/start"); say(w, "is on after", round(time.time() - t, 1), "s")
            except (RuntimeError, OSError) as e: s.refused[w] = time.time(); s.coming.pop(w, None); say("cannot start", w, repr(e)[:300])
        threading.Thread(target=go).start()
    def stop(s, w):
        "nothing new goes there; what runs there may finish"
        t = s.going[w] = time.time(); say("stop", w, "nobody needs it")
        def go():
            try:
                get(addr(w) + "/leave", {"x-key": KEY}, b""); end = time.time() + 600
                while time.time() < end:
                    time.sleep(1); d = leader([x for x in s.now if x != w]); m = d and d["machines"].get(w)
                    if d and (not m or m["leaving"] and not m["running"] and m["promised_gib"] == 0): break
                api("POST", f"instances/{w}/stop?discardLocalSsd=true"); say(w, "is off after", round(time.time() - t, 1), "s")
            except (RuntimeError, OSError) as e: say("cannot stop", w, repr(e)[:300])
            s.look = 0; s.going.pop(w, None)
        threading.Thread(target=go).start()
    def step(s):
        t = time.time()
        if t - s.look > 4: s.now = workers(); s.look = t
        d = leader([w for w, x in s.now.items() if x == "RUNNING"]); m = d["machines"] if d else {}
        for w in [w for w in s.coming if w in m and not m[w]["leaving"] or t - s.coming[w] > 240]: say(w, "serves after" if w in m else "did not come in", round(t - s.coming.pop(w), 1), "s")
        up = {w for w, x in s.now.items() if (x in ("RUNNING", "STAGING", "PROVISIONING") or w in s.coming) and w not in s.going and not m.get(w, {}).get("leaving")}
        want = MIN; ask, cores = (d["asked_for"], max(8, d["cores"])) if d else (0, 0)
        if d:
            s.high = (s.high or t) if ask > 1.5 * cores else None; s.low = (s.low or t) if ask <= cores - 8 else None
            if s.high and t - s.high >= UP_AFTER: want = min(MAX, max(len(m) + 1, math.ceil(ask / 12)))
        off = [w for w in sorted(s.now) if s.now[w] == "TERMINATED" and w not in up and w not in s.going and t - s.refused.get(w, 0) > 60]
        for w in off[:max(0, int(want) - len(up))]: s.start(w, f"for {ask} processors asked for, {cores} there")
        idle = [w for w in m if w in up and w != d["leads"]]
        if idle and s.low and t - s.low > DOWN_AFTER and len(up) > MIN and not s.going and not s.coming: s.low = t - DOWN_AFTER + 15; s.stop(min(idle, key=lambda w: m[w]["promised_gib"]))
def alive(x):
    try: socket.create_connection((f"10.10.0.{10 + x}", 22), .5).close(); return True
    except OSError: return False
def main():
    silent = None; S = Scaler(); say(ME, "keeps watch")
    while True:
        time.sleep(1); t = time.time()
        if healthy():
            silent = None
            if here():
                try: S.step()
                except Exception as e: say("scaler:", repr(e)[:300])
        else:
            silent = silent or t
            # the first of those still there goes at once, the next one only if that did not help
            if t - silent > 4 + 20 * sum(alive(x) for x in range(I)):
                try: take_over()
                except Exception as e: say("not taken over:", repr(e)[:300])
                silent = None
if __name__ == "__main__": main()
