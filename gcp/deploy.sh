#!/bin/bash
# deploy.sh: put the programs on all VMs that run (build the gate first: see README) and start them
cd "$(dirname "$0")"; . ./env.sh; COPYFILE_DISABLE=1 tar czf - -C .. src gcp/node-setup.sh | ssh -F ssh.conf c0 'rm -rf ~/up; mkdir ~/up; tar xzf - -C ~/up --warning=no-unknown-keyword; cd ~/up; cp ~/gate gate
[ -f ~/house.env ] || (umask 077; echo "INGEST_KEY=$(openssl rand -hex 24)" > ~/house.env)
umask 077; { cat ~/house.env; echo GATE=http://10.10.0.5:8901; } > ctl.env; { cat ctl.env; echo "VIRTAX_APIS=\"10.10.0.10 10.10.0.11 10.10.0.12\""; echo "VIRTAX_API_KEY=$(cat ~/vx/.virtax-state/api-key)"; echo "ARCHIVE='"$CLOUDSDK_CORE_PROJECT"'-customers"; } > node.env
for h in ${ONLY:-10 11 12 20 21 22 23}; do timeout 5 bash -c "echo > /dev/tcp/10.10.0.$h/22" 2>/dev/null || { echo "10.10.0.$h is off"; continue; }; tar czf - . | ssh 10.10.0.$h "rm -rf ~/in; mkdir ~/in; tar xzf - -C ~/in; sudo bash ~/in/gcp/node-setup.sh $h"; done'
