#!/bin/bash
# Run on a serving worker after scale.py fill and before scale.py verify.
set -euo pipefail
. "$(dirname "$0")/common.sh"
on "${1:-w0}" 'sudo bash -c "set -a; . /etc/forkdb.env; cd /opt/forkdb; exec python3 -"' < ../src/try_fork.py
