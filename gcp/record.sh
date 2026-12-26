#!/bin/bash
# Run only in a disposable demo deployment. The worker has vx and local access
# to the gate. The observer exports selected fields and no raw API responses.
set -euo pipefail
. "$(dirname "$0")/common.sh"
on "${1:-w0}" 'sudo bash -ec "set -a; . /etc/forkdb.env; cd /opt/forkdb; exec python3 -u -"' < ../demo/record.py
