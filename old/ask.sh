#!/bin/bash
# ask.sh DB "SQL" [WORKERS]: nothing of DB runs before or after. Example: ./ask.sh big "SELECT count() FROM events" 3
cd "$(dirname "$0")"; printf '%s' "$2" | ssh -F ssh.conf ctl "ssh 10.10.0.20 'curl -s -D /tmp/h --data-binary @- \"http://127.0.0.1:8900/query?db=$1&workers=${3:-1}\"; grep -i x-forkdb /tmp/h | cut -d: -f2-'"
