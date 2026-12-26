#!/bin/bash
# Watch this Terraform project's demo buckets from the operator's machine.
# A STOP file prevents new load-generator jobs. Cloud Monitoring is delayed.
set -euo pipefail
start=${1:?pass the UTC start time of this test, e.g. 2026-12-25T23:40:00Z}
limit=${2:-2.50}
. "$(dirname "$0")/common.sh"
while true; do
  code=0
  python3 ../src/bucket_cost.py --project "$CLOUDSDK_CORE_PROJECT" --start "$start" --threshold "$limit" || code=$?
  if [[ $code == 3 ]]; then
    [[ "$(tf output -raw project)" == "$CLOUDSDK_CORE_PROJECT" ]] || exit 1
    on x0 'umask 077; mkdir -p scale-run && touch scale-run/STOP'
    echo "Paused new scale.py jobs. Running requests can finish. Terraform resources still incur charges."
    exit 3
  fi
  if [[ $code != 0 ]]; then
    echo "Monitoring unavailable. Check the run and costs manually." >&2
    exit "$code"
  fi
  sleep 95
done
