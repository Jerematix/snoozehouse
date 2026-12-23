. ~/.vxenv; cd ~/fd
cat > d.py <<'P'
from engine import *
e=Engine(); db=Database(e,"big"); m=db.reader("w1"); q=lambda s:(lambda t:(m.q(s),ms(t))[1])(time.time())
print("cpu only 2e9 numbers ms", q("SELECT sum(number) FROM numbers_mt(2000000000)"), "hash+group 2e8", q("SELECT number%2000000 k, count() FROM numbers_mt(200000000) GROUP BY k FORMAT Null"), flush=True)
print("raw disk read MB/s", m.sh("f=$(ls -S /data/store/*/*/*/user.bin | head -1); ls -l $f | awk '{print $5/1e9\" GB\"}'; for i in 1 2; do echo 3 > /proc/sys/vm/drop_caches; dd if=$f of=/dev/null bs=1M iflag=direct count=2000 2>&1 | tail -1; done; echo 4 streams; echo 3 > /proc/sys/vm/drop_caches; s=$(date +%s%N); for j in 0 1 2 3; do dd if=$f of=/dev/null bs=1M skip=$((j*500)) count=500 iflag=direct 2>/dev/null & done; wait; echo $(( 2000*1048576*1000/($(date +%s%N)-s) )) MB/s; grep -iE 'huge|Cached' /proc/meminfo | head -4; cat /sys/block/vdb/queue/nr_requests /sys/block/vdb/queue/read_ahead_kb /sys/block/vda/queue/read_ahead_kb"))
for i in range(2): print("scan ms", q("SELECT sum(user) FROM events"), flush=True)
m.drop()
P
python3 d.py
