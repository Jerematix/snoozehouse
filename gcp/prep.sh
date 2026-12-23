#!/bin/bash
# prep.sh: write ssh.conf, then install virtax from c0 on all nodes, and build the gate there
set -e; cd "$(dirname "$0")"; . ./env.sh; IP=$(gcloud compute instances describe c0 --zone=$ZONE --format='value(networkInterfaces[0].accessConfigs[0].natIP)')
printf "Host c0\n  HostName $IP\nHost *\n  User ubuntu\n  IdentityFile $PWD/key\n  IdentitiesOnly yes\n  UserKnownHostsFile $PWD/known_hosts\n  StrictHostKeyChecking accept-new\n  ControlMaster auto\n  ControlPath ~/.ssh/vx-%%C\n  ControlPersist 10m\n" > ssh.conf
ssh -F ssh.conf c0 'umask 077; cat > ~/.ssh/id_ed25519' < inner
ssh -F ssh.conf c0 'printf "Host 10.10.0.*\n  StrictHostKeyChecking accept-new\n" > ~/.ssh/config; mkdir -p ~/vx; cat > ~/vx/cluster.toml' < <(sed "s/PROJECT-pool/$CLOUDSDK_CORE_PROJECT-pool/" cluster.toml)
ssh -F ssh.conf c0 'set -e; cd ~/vx; B=https://storage.googleapis.com/virtax-releases/latest; curl -fsSLO $B/virtax-install-linux-x86_64; curl -fsSLO $B/SHA256SUMS; grep " virtax-install-linux-x86_64$" SHA256SUMS | sha256sum -c; install -m755 virtax-install-linux-x86_64 virtax-install
for h in 10 11 12 20 21 22 23; do ssh 10.10.0.$h "sudo systemctl disable --now unattended-upgrades >/dev/null 2>&1; mountpoint -q /var/lib/virtax/storage && echo disk; hostname"; done
tmux new -d -s claude-up "./virtax-install up cluster.toml > up.log 2>&1; echo ended \$? >> up.log"; until grep -q ^ended up.log; do sleep 2; done; tail -12 up.log | cut -c1-300'
