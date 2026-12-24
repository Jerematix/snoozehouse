"on c0, once: give the log's disk a file system. Never when another machine has had it"
import os, subprocess, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "src")); import keeper as k
DEV = "/dev/disk/by-id/google-" + k.DISK
d = k.api("GET", f"disks/{k.DISK}", region=True); has = [u.split("/")[-1] for u in d.get("users", [])]
if not has and "lastAttachTimestamp" not in d:
    k.api("POST", f"instances/{k.ME}/attachDisk", {"source": d["selfLink"].split("/v1/")[1], "deviceName": k.DISK, "mode": "READ_WRITE"}); has = [k.ME]
if has != [k.ME]: sys.exit(print("the log's disk is in use already, at", has))
for _ in range(100):
    if os.path.exists(DEV): break
    time.sleep(.1)
# wipefs must succeed and find nothing: an error is no empty disk
if subprocess.run(["wipefs", "-n", DEV], check=True, capture_output=True, text=True).stdout.strip(): print("the log's disk has its file system")
else: subprocess.run(["mkfs.ext4", "-qF", DEV], check=True); print("the log's disk is formatted")
