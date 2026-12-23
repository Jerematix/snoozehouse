#!/bin/bash
# everything on Google Cloud: network, two buckets, three small control VMs, one disk for the log, four spot workers, one client.
# Only TCP 22 is open, to this machine's address
set -e; cd "$(dirname "$0")"; . ./env.sh; P=$CLOUDSDK_CORE_PROJECT; R=${ZONE%-*}; NODE=vx-node@$P.iam.gserviceaccount.com; CTL=vx-ctl@$P.iam.gserviceaccount.com
have() { "$@" >/dev/null 2>&1; }
ME=$(curl -s4 https://checkip.amazonaws.com)/32
have gcloud compute networks describe vx || gcloud compute networks create vx --subnet-mode=custom
have gcloud compute networks subnets describe vx --region=$R || gcloud compute networks subnets create vx --network=vx --region=$R --range=10.10.0.0/24 --enable-private-ip-google-access
have gcloud compute firewall-rules describe vx-in || gcloud compute firewall-rules create vx-in --network=vx --allow=tcp,udp,icmp --source-ranges=10.10.0.0/24
have gcloud compute firewall-rules describe vx-me && gcloud compute firewall-rules update vx-me --source-ranges=$ME || gcloud compute firewall-rules create vx-me --network=vx --allow=tcp:22 --source-ranges=$ME
for s in $NODE $CTL; do have gcloud iam service-accounts describe $s || { gcloud iam service-accounts create ${s%%@*}; sleep 15; }; done
have gcloud storage buckets describe gs://$P-pool || gcloud storage buckets create gs://$P-pool --location=$R --placement=$ZONE --default-storage-class=RAPID --enable-hierarchical-namespace --uniform-bucket-level-access
have gcloud storage buckets describe gs://$P-customers || gcloud storage buckets create gs://$P-customers --location=$R --default-storage-class=STANDARD --uniform-bucket-level-access --public-access-prevention --soft-delete-duration=0
for b in pool customers; do for r in objectUser legacyBucketReader; do gcloud storage buckets add-iam-policy-binding gs://$P-$b --member=serviceAccount:$NODE --role=roles/storage.$r >/dev/null; done; done
# what the keeper may do: start and stop the workers, and take the log's disk and the gate's address over
have gcloud iam roles describe forkdbKeeper --project=$P || gcloud iam roles create forkdbKeeper --project=$P --title="forkdb keeper" --permissions=compute.instances.get,compute.instances.list,compute.instances.start,compute.instances.stop,compute.instances.attachDisk,compute.instances.detachDisk,compute.instances.updateNetworkInterface,compute.disks.get,compute.disks.use,compute.subnetworks.use,compute.zoneOperations.get >/dev/null
gcloud projects add-iam-policy-binding $P --member=serviceAccount:$CTL --role=projects/$P/roles/forkdbKeeper --condition=None >/dev/null
# attaching to and starting a machine needs leave to use the machine's own account: of these two only
for s in $NODE $CTL; do gcloud iam service-accounts add-iam-policy-binding $s --member=serviceAccount:$CTL --role=roles/iam.serviceAccountUser >/dev/null; done
[ -f key ] || ssh-keygen -qt ed25519 -N '' -C vx -f key
C="--zone=$ZONE --image-family=ubuntu-2604-lts-amd64 --image-project=ubuntu-os-cloud --can-ip-forward --metadata=enable-oslogin=FALSE,block-project-ssh-keys=TRUE --boot-disk-size=30GB --boot-disk-type=pd-balanced"
# regional: it can be taken from a dead machine by force, and it is there twice
have gcloud compute disks describe log --region=$R || gcloud compute disks create log --region=$R --replica-zones=$ZONE,${ZONE2:-$R-c} --size=20GB --type=pd-balanced
[ -f inner ] || ssh-keygen -qt ed25519 -N '' -C vx-inner -f inner   # from c0 to the others
{ echo "ubuntu:$(cat key.pub)"; echo "ubuntu:$(cat inner.pub)"; } > keys.txt
for i in 0 1 2; do have gcloud compute instances describe c$i --zone=$ZONE || gcloud compute instances create c$i $C --metadata-from-file=ssh-keys=keys.txt --machine-type=e2-medium --service-account=$CTL --scopes=cloud-platform --network-interface=subnet=vx,private-network-ip=10.10.0.1$i & done; wait
# the log's disk gets its file system here, once and only when it is new. Whoever takes it over later never formats it
if ! gcloud compute disks describe log --region=$R --format='value(labels.formatted)' | grep -q yes; then
  gcloud compute instances attach-disk c0 --disk=log --disk-scope=regional --device-name=log --zone=$ZONE; sleep 30
  ssh -i key -o StrictHostKeyChecking=accept-new -o UserKnownHostsFile=known_hosts ubuntu@$(gcloud compute instances describe c0 --zone=$ZONE --format='value(networkInterfaces[0].accessConfigs[0].natIP)') 'D=/dev/disk/by-id/google-log; [ -z "$(sudo wipefs -n $D)" ] && sudo mkfs.ext4 -qF $D'
  gcloud compute disks update log --region=$R --update-labels=formatted=yes
fi
# one address for the gate, wherever it runs. The two ranges are those Google's health checks come from
have gcloud compute firewall-rules describe vx-health || gcloud compute firewall-rules create vx-health --network=vx --allow=tcp:8901 --source-ranges=35.191.0.0/16,130.211.0.0/22
have gcloud compute health-checks describe gate --region=$R || gcloud compute health-checks create http gate --region=$R --port=8901 --request-path=/health --check-interval=1s --timeout=1s --healthy-threshold=1 --unhealthy-threshold=2
have gcloud compute instance-groups unmanaged describe gate --zone=$ZONE || { gcloud compute instance-groups unmanaged create gate --zone=$ZONE; gcloud compute instance-groups unmanaged add-instances gate --zone=$ZONE --instances=c0,c1,c2; }
have gcloud compute backend-services describe gate --region=$R || { gcloud compute backend-services create gate --region=$R --load-balancing-scheme=INTERNAL --protocol=TCP --health-checks=gate --health-checks-region=$R --network=vx --connection-draining-timeout=0; gcloud compute backend-services add-backend gate --region=$R --instance-group=gate --instance-group-zone=$ZONE; }
have gcloud compute forwarding-rules describe gate --region=$R || gcloud compute forwarding-rules create gate --region=$R --load-balancing-scheme=INTERNAL --network=vx --subnet=vx --address=10.10.0.5 --ip-protocol=TCP --ports=8901 --backend-service=gate --backend-service-region=$R
for i in 0 1 2 3; do have gcloud compute instances describe w$i --zone=$ZONE || gcloud compute instances create w$i $C --metadata-from-file=ssh-keys=keys.txt,startup-script=worker-start.sh --service-account=$NODE --scopes=storage-rw --machine-type=n2-highmem-8 --min-cpu-platform="Intel Ice Lake" --enable-nested-virtualization --provisioning-model=SPOT --instance-termination-action=STOP --max-run-duration=8h --discard-local-ssds-at-termination-timestamp=true --local-ssd=interface=NVME --network-interface=subnet=vx,private-network-ip=10.10.0.2$i & done; wait
# a customer's machine, outside the cluster: the tests ask from here
have gcloud compute instances describe x0 --zone=$ZONE || gcloud compute instances create x0 --zone=$ZONE --image-family=ubuntu-2604-lts-amd64 --image-project=ubuntu-os-cloud --metadata=enable-oslogin=FALSE,block-project-ssh-keys=TRUE --metadata-from-file=ssh-keys=keys.txt --boot-disk-size=10GB --boot-disk-type=pd-standard --no-service-account --no-scopes --machine-type=e2-standard-4 --provisioning-model=SPOT --instance-termination-action=STOP --max-run-duration=8h --network-interface=subnet=vx,private-network-ip=10.10.0.30
gcloud compute instances list --format='table(name,machineType.basename(),status,scheduling.provisioningModel,networkInterfaces[0].networkIP,networkInterfaces[0].accessConfigs[0].natIP)'
