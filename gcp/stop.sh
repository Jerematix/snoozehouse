#!/bin/bash
# stop.sh: stop paying for the machines (disks and buckets stay). A script, since Terraform's provider cannot stop a VM with a local SSD
. "$(dirname "$0")/common.sh"
# the keepers first, or they would start workers again
gcloud compute instances stop c0 c1 c2 x0 --zone="$ZONE"; gcloud compute instances stop w0 w1 w2 w3 --discard-local-ssd=true --zone="$ZONE"
# the balancer's rule costs money without machines too
tf destroy -target=google_compute_forwarding_rule.gate
gcloud compute instances list --format='table(name,status)'
