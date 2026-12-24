# for the scripts here: which project and zone, from Terraform's state, and ssh to a VM by its name. KEY=FILE when your ssh does not find the key by itself
cd "$(dirname "${BASH_SOURCE[0]}")" || exit
tf() { terraform -chdir=../terraform "$@"; }
CLOUDSDK_CORE_PROJECT=$(tf output -no-color -raw project 2>/dev/null); ZONE=$(tf output -no-color -raw zone 2>/dev/null)
[[ $CLOUDSDK_CORE_PROJECT =~ ^[a-z][a-z0-9-]+$ && $ZONE =~ ^[a-z0-9-]+$ ]] || { echo "nothing here yet: terraform -chdir=terraform apply"; exit 1; }
export CLOUDSDK_CORE_PROJECT ZONE CLOUDSDK_CORE_DISABLE_PROMPTS=1
ip() { gcloud compute instances describe "$1" --zone="$ZONE" --format='value(networkInterfaces[0].accessConfigs[0].natIP)'; }   # another one after each start
OPT=(${KEY:+-i "$KEY"} -o User=ubuntu -o UserKnownHostsFile="$PWD/known_hosts.vms" -o StrictHostKeyChecking=accept-new -o ConnectTimeout=8 -o ControlPath=none)
on() { local h=$1; shift; ssh "${OPT[@]}" -o HostKeyAlias="$h" "$(ip "$h")" "$@"; }   # on VM COMMAND
