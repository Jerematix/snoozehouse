#!/bin/bash
# pool.sh [WORKERS...]: (re)start the router on w0, with these workers only
cd "$(dirname "$0")"; W="${*:-w0}"; ./push.sh
ssh -F ssh.conf ctl "ssh 10.10.0.20 'cd ~/fd; . ~/.vxenv; [ -f pool.pid ] && kill \$(cat pool.pid) 2>/dev/null; sleep 1; tmux has-session -t claude-pool 2>/dev/null && tmux kill-session -t claude-pool; rm -f pool.log; python3 sweep.py; tmux new -d -s claude-pool \"WORKERS=\\\"$W\\\" ${POOLENV} python3 pool.py 2>&1 | tee pool.log\"; for i in \$(seq 60); do grep -qs ready pool.log && break; sleep .5; done; cat pool.log
python3 -c \"import json,glob,os;json.dump({os.path.basename(f)[3:-5]:json.load(open(f)).get(\\\"rows\\\",0) for f in glob.glob(\\\"/home/ubuntu/db-*.json\\\")},open(\\\"versions.json\\\",\\\"w\\\"))\"'
ssh 10.10.0.20 'cd ~/fd; cp versions.json bench100.py ~/; cd; tar czf - versions.json plan.json trace.tsv ingest.env bench100.py' | ssh 10.10.0.22 'tar xzf -'"
