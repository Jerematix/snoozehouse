#!/bin/bash
# Google runs this at every start of a control VM or worker, with what the machine is for added below (see machines.tf)
exec > >(tee -a /var/log/snoozehouse.log) 2>&1
set -eEuo pipefail; export HOME=/root DEBIAN_FRONTEND=noninteractive; trap 'echo "failed: $BASH_COMMAND" >&2' ERR
meta() { curl -fsS -H "Metadata-Flavor: Google" "http://metadata.google.internal/computeMetadata/v1/$1"; }
token() { meta instance/service-accounts/default/token | python3 -c 'import json, sys; print("Authorization: Bearer", json.load(sys.stdin)["access_token"])'; }
BUCKET=$(meta project/project-id)-setup
bucket() { curl -fsS -H @<(token) "${@:2}" "https://storage.googleapis.com/$BUCKET/$1"; }   # bucket NAME [CURL ARGS]
patient() { for _ in $(seq 180); do "$@" 2>/dev/null && return; sleep 5; done; echo "waited 15 minutes for: $*"; return 1; }
base() {   # what virtax-install needs: c0 may come in by ssh, with a key only c0 has, and apt knows its packages
  systemctl disable --now unattended-upgrades apt-daily.timer apt-daily-upgrade.timer || true
  patient bucket c0.pub -o /run/c0.pub; echo "from=\"10.10.0.10\" $(cat /run/c0.pub)" > /etc/ssh/house_ubuntu; chmod 644 /etc/ssh/house_ubuntu
  echo 'AuthorizedKeysFile .ssh/authorized_keys /etc/ssh/house_%u' > /etc/ssh/sshd_config.d/10-house.conf; sshd -t; systemctl try-reload-or-restart ssh
  patient apt-get update -q; touch /run/house-ready
}
