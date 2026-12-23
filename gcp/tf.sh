#!/bin/bash
# tf.sh ARGS: terraform (or tofu) with what env.sh and the keys say, as the account gcloud uses. For instance: tf.sh plan
set -e; cd "$(dirname "$0")"; . ./env.sh
[ -f key ] || ssh-keygen -qt ed25519 -N '' -C vx -f key
[ -f inner ] || ssh-keygen -qt ed25519 -N '' -C vx-inner -f inner   # from c0 to the others
export GOOGLE_OAUTH_ACCESS_TOKEN=$(gcloud auth print-access-token) TF_VAR_project=$CLOUDSDK_CORE_PROJECT TF_VAR_zone=$ZONE TF_VAR_second_zone=${ZONE2:-${ZONE%-*}-c}
export TF_VAR_ssh_from="[\"$(curl -fs4 https://checkip.amazonaws.com)/32\"]" TF_VAR_ssh_public_keys="[\"$(cat key.pub)\",\"$(cat inner.pub)\"]"
T=$(command -v terraform || command -v tofu) || { echo "terraform or tofu is missing"; exit 1; }
[ -d ../terraform/.terraform ] || $T -chdir=../terraform init -input=false
exec $T -chdir=../terraform "$@"
