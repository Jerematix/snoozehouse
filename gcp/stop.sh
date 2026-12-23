#!/bin/bash
# stop.sh: stop paying for the machines (disks and buckets stay). stop.sh all: delete the whole project
cd "$(dirname "$0")"; . ./env.sh
if [ "$1" = all ]; then read -p "delete project $CLOUDSDK_CORE_PROJECT with everything in it? type yes: " a; [ "$a" = yes ] && gcloud projects delete $CLOUDSDK_CORE_PROJECT; exit; fi
# the keepers first, or they would start workers again
gcloud compute instances stop c0 c1 c2 x0 --zone=$ZONE; gcloud compute instances stop w0 w1 w2 w3 --discard-local-ssd=true --zone=$ZONE
# the balancer's rule costs money without machines too; start.sh makes it again
gcloud compute forwarding-rules delete gate --region=${ZONE%-*}
gcloud compute instances list --format='table(name,status)'
