#!/bin/bash
# start.sh: after stop.sh: the machines, then the gate's address with Terraform. The keepers bring the gate up and add workers by themselves
. "$(dirname "$0")/common.sh"
gcloud compute instances start c0 c1 c2 w0 w1 x0 --zone="$ZONE"; tf apply
