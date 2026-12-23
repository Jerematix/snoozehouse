"""Each customer's own place in a bucket: gs://BUCKET/NAME/. It holds the parts of the newest version, as ClickHouse wrote
them with the customer's key, and a list of them. It is enough to bring the database back without virtax.

Whoever writes there does it with a token that is good for this one prefix and for an hour."""
import subprocess, threading; from vm import *
BUCKET = os.environ.get("ARCHIVE", ""); META = "http://metadata.google.internal/computeMetadata/v1/instance/"; T, LOCK = {}, threading.Lock()
def meta(p, timeout=2): return urllib.request.urlopen(urllib.request.Request(META + p, headers={"Metadata-Flavor": "Google"}), timeout=timeout).read().decode()
def token(name, role="objectUser"):
    with LOCK:
        if (name, role) in T and T[name, role][1] > time.time() + 300: return T[name, role][0]
    own = json.loads(meta("service-accounts/default/token"))["access_token"]; r = f"projects/_/buckets/{BUCKET}"
    b = {"accessBoundary": {"accessBoundaryRules": [{"availableResource": f"//storage.googleapis.com/{r}", "availablePermissions": [f"inRole:roles/storage.{role}"],
         "availabilityCondition": {"expression": f"resource.name.startsWith('{r}/objects/{name}/') || api.getAttribute('storage.googleapis.com/objectListPrefix', '').startsWith('{name}/')"}}]}}
    d = json.loads(urllib.request.urlopen("https://sts.googleapis.com/v1/token", timeout=10, data=urllib.parse.urlencode({"grant_type": "urn:ietf:params:oauth:grant-type:token-exchange", "requested_token_type": "urn:ietf:params:oauth:token-type:access_token", "subject_token_type": "urn:ietf:params:oauth:token-type:access_token", "subject_token": own, "options": json.dumps(b)}).encode()).read())
    with LOCK: T[name, role] = (d["access_token"], time.time() + int(d.get("expires_in", 1800)))
    return d["access_token"]
def ask(method, name, obj, body=None, tok=None):
    c = http.client.HTTPSConnection("storage.googleapis.com", timeout=120); h = {"Authorization": "Bearer " + (tok or token(name))}
    if body is not None and not isinstance(body, bytes): h["Transfer-Encoding"] = "chunked"; c.request(method, f"/{BUCKET}/{urllib.parse.quote(obj)}", body=body, headers=h, encode_chunked=True)
    else: c.request(method, f"/{BUCKET}/{urllib.parse.quote(obj)}", body=body, headers=h)
    r = c.getresponse()
    if r.status >= 300: raise RuntimeError(f"{method} {obj}: {r.status} {r.read()[:200]}")
    return r
def pipe(m, cmd, **k): return subprocess.Popen(["vx", "machine", "exec", *(["--input"] if "stdin" in k else []), m.id, "--", "bash", "-c", cmd], env=os.environ | {"VIRTAX_API": APIS[0]}, **k)
def store(db, m, old):
    "from the writer's machine, before its disk is put away: every part the bucket does not have yet. Answers part -> object"
    m.q("SYSTEM STOP MERGES"); have = {n: p for n, p in (l.split("\t") for l in m.q("SELECT name, path FROM system.parts WHERE active AND table='events' FORMAT TSV").splitlines())}; new = {}
    def one(n):
        obj = f"{db.name}/parts/{n}-{uuid.uuid4().hex[:12]}.tar"; p = pipe(m, f"tar c -C '{os.path.dirname(have[n].rstrip('/'))}' '{n}'", stdout=subprocess.PIPE)
        try: ask("PUT", db.name, obj, iter(lambda: p.stdout.read(1 << 20), b"")).read()
        finally: p.stdout.close(); bad = p.wait()
        if bad: raise RuntimeError(f"tar of {n} ended with {bad}")
        new[n] = obj
    todo = [n for n in have if n not in old]
    with cf.ThreadPoolExecutor(4) as ex: list(ex.map(one, todo))
    return {n: old[n] for n in have if n in old} | new
def publish(db, d, old):
    "after the version is recorded: the list, then what no list names any more goes"
    ask("PUT", db.name, f"{db.name}/version.json", json.dumps({"rows": d["rows"], "upto": d["upto"], "uuid": d["uuid"], "columns": db.c["columns"], "order": db.c["order"], "parts": d["parts"]}).encode()).read(); clear(db, set(old.values()) - set(d["parts"].values()))
def clear(db, objs):
    for o in objs:
        try: ask("DELETE", db.name, o).read()
        except Exception as e: print("left in the bucket:", o, repr(e)[:120], flush=True)
def fetch(db, m, d):
    "into an empty plugged disk: the parts, then the tables can be attached"
    path = f"/data/store/{d['uuid'][:3]}/{d['uuid']}"; m.sh(f"mkdir -p {path}")
    def one(o):
        r = ask("GET", db.name, o); p = pipe(m, f"tar x -C {path}", stdin=subprocess.PIPE)
        while b := r.read(1 << 20): p.stdin.write(b)
        p.stdin.close()
        if p.wait(): raise RuntimeError(f"cannot unpack {o}")
    with cf.ThreadPoolExecutor(4) as ex: list(ex.map(one, d["parts"].values()))
