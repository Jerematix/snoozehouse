#!/bin/bash
# power.sh: rows go in without a pause while the gate's VM loses its power (src/demo.py power, on x0)
cd "$(dirname "$0")"; . ./env.sh; ip() { gcloud compute instances describe $1 --zone=$ZONE --format='value(networkInterfaces[0].accessConfigs[0].natIP)'; }
on() { h=$1; shift; ssh -n -F ssh.conf -o HostKeyAlias=$h -o ControlPath=none -o ConnectTimeout=8 $(ip $h) "$@"; }
for h in x0 c0 c1 c2; do ssh-keygen -R $h -f known_hosts >/dev/null 2>&1; done
G=$(on x0 'for i in 0 1 2; do curl -sm1 http://10.10.0.1$i:8901/health >/dev/null && echo c$i; done'); GI=$(ip $G); echo "the gate is at $G"
on x0 'tmux new -d -s claude-demo "set -a; . ./house.env; date +%s.%N > power.t0; python3 demo.py power > power.log 2>&1"; sleep 22'
ssh -n -F ssh.conf -o HostKeyAlias=$G -o ControlMaster=no -o ControlPath=none -o ServerAliveInterval=2 $GI "date +%s.%N; sudo bash -c 'echo 1 > /proc/sys/kernel/sysrq; echo o > /proc/sysrq-trigger'" 2>/dev/null | head -1 | sed 's/^/power off at /'
on x0 'until ! tmux has-session -t claude-demo 2>/dev/null; do sleep 3; done; echo "started at $(cat power.t0)"; tail -1 power.log'; on x0 'cat demo-power.json' > ../results/demo-power.json
gcloud compute instances start $G --zone=$ZONE >/dev/null 2>&1
for h in c0 c1 c2; do [ $h != $G ] && echo "- $h" && on $h 'sudo journalctl -u keeper --since -6min --no-pager -o short-unix | cut -c1-17,60-220 | grep -v systemd'; done
