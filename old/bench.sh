#!/bin/bash
# bench.sh MINUTES SPEEDUP [FROM_HOUR]: from w2, the outside
cd "$(dirname "$0")"; ssh -F ssh.conf ctl "ssh 10.10.0.22 'set -a; . ./ingest.env; FROM_HOUR=${3:-0} python3 bench100.py $1 $2 2>&1 | tee bench.log'"
