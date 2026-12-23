"try_bucket.py A B, on a worker with its environment: what a token for customer A's place in the bucket opens, and what lies there"
import archive, sys; from vm import *
a, b = sys.argv[1:3]
def can(what, f):
    try: r = f(); print(f"{what}: yes", r)
    except Exception as e: print(f"{what}: no,", str(e)[-230:].replace("\n", " ")[:120])
t = archive.token(a); v = json.loads(archive.ask("GET", a, f"{a}/version.json").read()); other = json.loads(archive.ask("GET", b, f"{b}/version.json").read()); p, q = next(iter(v["parts"].values())), next(iter(other["parts"].values()))
print("rows", v["rows"], "parts", len(v["parts"]))
can(f"{a}'s token reads {a}'s part", lambda: len(archive.ask("GET", a, p).read())); can(f"{a}'s token reads {b}'s part", lambda: len(archive.ask("GET", b, q, tok=t).read()))
can(f"{a}'s token writes to {b}", lambda: archive.ask("PUT", b, f"{b}/x", b"x", tok=t).status); can(f"{a}'s token deletes from {b}", lambda: archive.ask("DELETE", b, q, tok=t).status)
def ls(prefix): c = http.client.HTTPSConnection("storage.googleapis.com"); c.request("GET", f"/storage/v1/b/{archive.BUCKET}/o?maxResults=3&prefix={prefix}", headers={"Authorization": "Bearer " + t}); r = c.getresponse(); d = json.loads(r.read()); return len(d["items"]) if r.status == 200 else (_ for _ in ()).throw(RuntimeError(str(r.status) + " " + d["error"]["message"]))
can(f"{a}'s token lists {a}/", lambda: ls(a + "/")); can(f"{a}'s token lists {b}/", lambda: ls(b + "/")); can(f"{a}'s token lists all", lambda: ls(""))
raw = archive.ask("GET", a, p).read(); print("anything readable in the part:", [w for w in (b"/p/1", b"DE") if raw.count(w) > len(raw) / 2000], "files start with", raw[raw.find(b"ENC"):][:3])
