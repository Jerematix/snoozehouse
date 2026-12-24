# c0 only: at its first start it installs virtax on all nodes, builds the gate, and puts the programs on the nodes. A run that broke off goes on
# at the next start, or with gcp/deploy.sh, which also brings changed programs
H=/root/house; mkdir -p $H/vx /root/.ssh; chmod 700 $H /root/.ssh; cd $H
[ ! -e ready ] || { echo "set up already"; exit 0; }
echo "$(date -u +%T) setting up"
[ -f /root/.ssh/id_ed25519 ] || ssh-keygen -qt ed25519 -N '' -C c0 -f /root/.ssh/id_ed25519
printf 'Host 10.10.0.*\n  User ubuntu\n  StrictHostKeyChecking accept-new\n  ConnectTimeout 5\n' > /root/.ssh/config
patient bucket c0.pub -T /root/.ssh/id_ed25519.pub; base

patient bucket house.json -o house.json; rm -rf in
python3 - <<'P'
import json, pathlib
for name, text in json.load(open("house.json")).items(): p = pathlib.Path("in", name); p.parent.mkdir(parents=True, exist_ok=True); p.write_text(text)
P
cp in/cluster.toml vx/cluster.toml
nodes() { python3 -c 'import sys, tomllib; d = tomllib.load(open("vx/cluster.toml", "rb")); print(*[n["at"] for k in sys.argv[1:] for n in d[k]])' "$@"; }
up() { ssh -n "$1" 'test -e /run/house-ready'; }

# virtax, when it is new or its file has changed: then every node has to be there
if ! sha256sum --status -c vx/installed 2>/dev/null; then
  for h in $(nodes control worker); do patient up "$h"; echo "$h is there"; done
  (V=$(python3 -c 'import tomllib; print(tomllib.load(open("vx/cluster.toml", "rb"))["release"]["version"])'); B=https://storage.googleapis.com/virtax-releases/releases/$V
  cd vx; curl -fsSLO "$B/virtax-install-linux-x86_64"; curl -fsSLO "$B/SHA256SUMS"; grep ' virtax-install-linux-x86_64$' SHA256SUMS | sha256sum -c; install -m755 virtax-install-linux-x86_64 virtax-install
  ./virtax-install up cluster.toml)
  sha256sum vx/cluster.toml > vx/installed
fi

echo "building the gate"; command -v cargo >/dev/null || apt-get install -yq cargo >/dev/null
CARGO_TARGET_DIR=$H/target cargo build --release --locked --manifest-path in/ingester/Cargo.toml

# the house key, and what each program needs to know
[ -f house.env ] || { K=$(openssl rand -hex 24); (umask 077; echo "INGEST_KEY=$K" > house.env); }
API=$(cat vx/.virtax-state/api-key); PROJECT=$(meta project/project-id)
(umask 077; { cat house.env; echo GATE=http://10.10.0.5:8901; } > in/ctl.env
{ cat in/ctl.env; echo "VIRTAX_APIS=\"$(nodes control)\""; echo "VIRTAX_API_KEY=$API"; echo "ARCHIVE=$PROJECT-customers"; } > in/node.env)
cp target/release/ingester in/gate

# the log's disk gets its file system here, once: only if no machine has ever had it, or this one has it and it is empty. No keeper ever formats it
(set -a; . ./house.env; python3 in/boot/log-disk.py)

for h in $(nodes control worker); do
  up "$h" 2>/dev/null || { echo "$h is off: it keeps the programs it has"; continue; }
  tar czf - -C in src boot gate ctl.env node.env | ssh "$h" "rm -rf ~/in; (umask 077; mkdir ~/in; tar xzf - -C ~/in); sudo bash ~/in/boot/node-setup.sh ${h##*.} && rm -rf ~/in"
done

gate() { for h in $(nodes control); do curl -fsm2 "http://$h:8901/health" && return; done; return 1; }
echo "waiting for the gate"; patient gate
for h in $(nodes worker); do up "$h" 2>/dev/null && { echo "engines, on $h"; ssh -n "$h" 'sudo bash -c "set -a; . /etc/forkdb.env; exec python3 /opt/forkdb/build.py"'; break; }; done
touch ready; echo "$(date -u +%T) Snoozehouse is ready"
