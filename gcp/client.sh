#!/bin/bash
# client.sh "COMMAND": on x0, a customer's machine outside the cluster, with src/ and the house key at hand
set -euo pipefail
. "$(dirname "$0")/common.sh"
COPYFILE_DISABLE=1 tar czf - -C ../src try.py scale.py load100.py bench100.py demo.py report.py day.tsv sizes.tsv | on x0 'tar xzf - --warning=no-unknown-keyword'
on c0 'sudo cat /root/house/house.env' | on x0 'umask 077; cat > house.env'
on x0 "set -a; . ./house.env; $1"
