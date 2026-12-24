#!/bin/bash
# deploy.sh: after terraform apply has brought changed programs: c0 puts them on all nodes that run. While c0 is still setting up, or when that broke off, it follows or goes on
. "$(dirname "$0")/common.sh"
on c0 'sudo bash -s' <<'E2'
U=google-startup-scripts; L=/var/log/snoozehouse.log; busy() { [ "$(systemctl is-active $U)" = activating ]; }
if busy; then N=1; else N=$(($(wc -l < $L) + 1)); rm -f /root/house/ready; systemctl restart --no-block $U; sleep 2; fi
tail -n +$N -F $L & while busy; do sleep 2; done; sleep 1; kill $!; [ -e /root/house/ready ]
E2
