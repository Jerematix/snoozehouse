#!/bin/bash
# chaos.sh: the whole day in 30 minutes, starting with the fewest workers. The gate's VM loses its power, later the leading worker.
. "$(dirname "$0")/common.sh"
off() { echo "$(date -u +%T) power off $1"; ssh -n "${OPT[@]}" -o HostKeyAlias=$1 -o ServerAliveInterval=2 $(ip $1) "sudo bash -c 'echo 1 > /proc/sys/kernel/sysrq; echo o > /proc/sysrq-trigger'" >/dev/null 2>&1; }
on x0 'rm -f bench.log; tmux new -d -s claude-bench "set -a; . ./house.env; FROM_HOUR=0 python3 bench100.py 30 48 > bench.log 2>&1"; until grep -q questions bench.log; do sleep 2; done; date -u +%T; head -2 bench.log'
sleep 360; G=$(on x0 'for i in 0 1 2; do curl -sm1 http://10.10.0.1$i:8901/health >/dev/null && echo c$i; done'); off $G
sleep 240; gcloud compute instances start $G --zone=$ZONE >/dev/null 2>&1; echo "$(date -u +%T) $G has power again"
sleep 160; L=$(on x0 '. ./house.env; for i in 0 1 2 3; do curl -sm1 -H "x-key: $INGEST_KEY" http://10.10.0.2$i:8900/ | grep -q "\"leading\": true" && echo w$i; done'); off $L
on x0 'until ! tmux has-session -t claude-bench 2>/dev/null; do sleep 5; done; cut -c1-700 bench.log | tail -50; ls -t result-*.json | head -1 | xargs cat > last.json'; on x0 'cat last.json' > ../results/chaos.json; python3 ../src/report.py ../results/chaos.json
mkdir -p ../logs
for h in c0 c1 c2; do on $h 'sudo journalctl -u keeper --since -45min --no-pager -o short-iso | grep -v systemd | cut -c12-19,40-300' > ../logs/$h.txt; done
for h in w0 w1 w2 w3; do on $h 'sudo journalctl -u node --since -45min --no-pager -o short-iso | grep -v systemd | cut -c12-19,40-300' > ../logs/$h.txt; done; exit 0
