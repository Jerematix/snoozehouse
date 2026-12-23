#!/bin/bash
# up.sh: everything on Google Cloud, as ../terraform says; it shows the plan and asks first. Then the log's disk gets its file system,
# once and only when it is new and empty: whoever takes it over later never formats it
set -e; cd "$(dirname "$0")"; . ./env.sh; R=${ZONE%-*}; ./tf.sh apply "$@"
if ! gcloud compute disks describe log --region=$R --format='value(labels.formatted)' | grep -q yes; then
  gcloud compute disks describe log --region=$R --format='value(users)' | grep -q . || gcloud compute instances attach-disk c0 --disk=log --disk-scope=regional --device-name=log --zone=$ZONE
  IP=$(gcloud compute instances describe c0 --zone=$ZONE --format='value(networkInterfaces[0].accessConfigs[0].natIP)')
  for i in $(seq 12); do ssh -i key -o IdentitiesOnly=yes -o ConnectTimeout=10 -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=known_hosts ubuntu@$IP true 2>/dev/null && break; sleep 10; done
  ssh -i key -o IdentitiesOnly=yes -o UserKnownHostsFile=known_hosts ubuntu@$IP 'set -e; D=/dev/disk/by-id/google-log; [ -e $D ]; [ -n "$(sudo wipefs -n $D)" ] || sudo mkfs.ext4 -qF $D'
  gcloud compute disks update log --region=$R --update-labels=formatted=yes
fi
