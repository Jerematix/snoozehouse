cd ~/fd; . ~/.vxenv; python3 sweep.py; rm -rf ~/buffer/live; tmux kill-session -t claude-front 2>/dev/null
tmux new -d -s claude-front ". ~/.vxenv; FLUSH=${FLUSH:-30} python3 front.py > front.log 2>&1"; sleep 1
timeout $(( ${SECS:-150} + 120 )) python3 ingest_test.py ${SECS:-150} 2>&1 | tail -40; kill -USR1 $(cat front.pid); sleep 1; echo ---; tail -70 front.log; vx machine list
