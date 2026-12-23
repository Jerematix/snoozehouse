. ~/.vxenv; cd ~/fd
cat > d2.py <<'P'
from engine import *
e=Engine(); m=e.fork("w1","diag"); m.ready()
q=lambda s,**k:(lambda t:(m.q(s,**k),ms(t))[1])(time.time())
print(m.sh("nproc; grep -m1 -o 'model name.*' /proc/cpuinfo; grep -m1 flags /proc/cpuinfo | grep -oE 'avx2|avx512[a-z]*|bmi2|constant_tsc|nonstop_tsc|hypervisor' | sort -u | tr '\\n' ' '; echo; cat /sys/devices/system/clocksource/clocksource0/current_clocksource; uname -r; cat /proc/cmdline | cut -c1-300; ls /sys/kernel/mm"))
print("max_threads", m.q("SELECT getSetting('max_threads')"))
for t in (1,2,4,8): print(t, "threads: sum 2e9", [q("SELECT sum(number) FROM numbers_mt(2000000000)", max_threads=t) for _ in range(2)], "hash 2e8", [q("SELECT number%2000000 k, count() FROM numbers_mt(200000000) GROUP BY k FORMAT Null", max_threads=t) for _ in range(3)], flush=True)
print(m.sh("head -1 /proc/stat; grep -E 'LOC|RES|CAL|TLB' /proc/interrupts"))
m.drop()
P
python3 d2.py
