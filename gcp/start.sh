#!/bin/bash
# start.sh: after stop.sh: the gate's address and the machines. The keepers bring the gate up and add workers by themselves
cd "$(dirname "$0")"; . ./env.sh; R=${ZONE%-*}
gcloud compute forwarding-rules describe gate --region=$R >/dev/null 2>&1 || gcloud compute forwarding-rules create gate --region=$R --load-balancing-scheme=INTERNAL --network=vx --subnet=vx --address=10.10.0.5 --ip-protocol=TCP --ports=8901 --backend-service=gate --backend-service-region=$R
gcloud compute instances start c0 c1 c2 w0 w1 x0 --zone=$ZONE
IP=$(gcloud compute instances describe c0 --zone=$ZONE --format='value(networkInterfaces[0].accessConfigs[0].natIP)'); sed "s/HostName .*/HostName $IP/" ssh.conf > ssh.new && mv ssh.new ssh.conf; ssh-keygen -R $IP -f known_hosts >/dev/null 2>&1; true
