#!/bin/bash
# the same rush on one worker and on three, then two busy hours at a gentler pace on one
cd "$(dirname "$0")"; run() { ssh -F ssh.conf ctl "ssh 10.10.0.22 'set -a; . ./ingest.env; FROM_HOUR=$4 python3 bench100.py $2 $3 > bench.log 2>&1; tail -4 bench.log | cut -c1-500; ls -t result-*.json | head -1 | xargs cat > last.json'"; ssh -F ssh.conf ctl "ssh 10.10.0.22 cat last.json" > ../results/$1.json; python3 ../src/report.py ../results/$1.json; ssh -F ssh.conf ctl "ssh 10.10.0.20 'grep -v folded ~/fd/pool.log | cut -c1-260 | tail -8'"; }
./pool.sh w0; run rush-1-worker 5 48 8.8
./pool.sh w0 w1 w2; run rush-3-workers 5 48 8.8
POOLENV="KEEP=60" ./pool.sh w0; run calm-1-worker 15 8 9
