#!/bin/bash
# chaos.sh: the whole day in 30 minutes, starting with the fewest workers. The gate's VM loses its power, later the leading worker.
cd "$(dirname "$0")"; . ./env.sh; ip() { gcloud compute instances describe $1 --zone=$ZONE --format='value(networkInterfaces[0].accessConfigs[0].natIP)'; }
on() { h=$1; shift; ssh -F ssh.conf -o HostKeyAlias=$h -o ControlPath=none -o ConnectTimeout=5 $(ip $h) "$@"; }   # a VM has another address after each start
off() { echo "$(date -u +%T) power off $1"; ssh -F ssh.conf -o HostKeyAlias=$1 -o ControlMaster=no -o ControlPath=none -o ServerAliveInterval=2 $(ip $1) "sudo bash -c 'echo 1 > /proc/sys/kernel/sysrq; echo o > /proc/sysrq-trigger'" >/dev/null 2>&1; }
X=$(ip x0); ssh -F ssh.conf $X 'rm -f bench.log; tmux new -d -s claude-bench "set -a; . ./house.env; FROM_HOUR=0 python3 bench100.py 30 48 > bench.log 2>&1"; until grep -q questions bench.log; do sleep 2; done; date -u +%T; head -2 bench.log'
sleep 360; G=$(ssh -F ssh.conf $X 'for i in 0 1 2; do curl -sm1 http://10.10.0.1$i:8901/health >/dev/null && echo c$i; done'); off $G
sleep 240; gcloud compute instances start $G --zone=$ZONE >/dev/null 2>&1; echo "$(date -u +%T) $G has power again"
sleep 160; L=$(ssh -F ssh.conf $X '. ./house.env; for i in 0 1 2 3; do curl -sm1 -H "x-key: $INGEST_KEY" http://10.10.0.2$i:8900/ | grep -q "\"leading\": true" && echo w$i; done'); off $L
ssh -F ssh.conf $X 'until ! tmux has-session -t claude-bench 2>/dev/null; do sleep 5; done; cut -c1-700 bench.log | tail -50; ls -t result-*.json | head -1 | xargs cat > last.json'; ssh -F ssh.conf $X 'cat last.json' > ../results/chaos.json; python3 ../src/report.py ../results/chaos.json
mkdir -p ../logs
for h in c0 c1 c2; do on $h 'sudo journalctl -u keeper --since -45min --no-pager -o short-iso | grep -v systemd | cut -c12-19,40-300' > ../logs/$h.txt; done
for h in w0 w1 w2 w3; do on $h 'sudo journalctl -u node --since -45min --no-pager -o short-iso | grep -v systemd | cut -c12-19,40-300' > ../logs/$h.txt; done; exit 0
