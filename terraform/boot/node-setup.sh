#!/bin/bash
# on each node, from c0: the control VMs keep the gate, the workers run a node
set -e; cd "$(dirname "$0")/.."; install -d /opt/forkdb; install -m644 src/*.py src/*.xml /opt/forkdb/
if [ $1 -lt 20 ]; then
  install -m755 gate /opt/forkdb/gate.new; mv /opt/forkdb/gate.new /opt/forkdb/gate; install -m600 ctl.env /etc/forkdb.env
  printf '[Unit]\nRequiresMountsFor=/log\nConditionPathIsMountPoint=/log\nStartLimitIntervalSec=0\n[Service]\nEnvironmentFile=/etc/forkdb.env\nExecStart=/opt/forkdb/gate 0.0.0.0:8901 /log/log\nRestart=always\nRestartSec=0.2\n' > /etc/systemd/system/ingester.service
  printf '[Unit]\nStartLimitIntervalSec=0\n[Service]\nEnvironmentFile=/etc/forkdb.env\nExecStart=/usr/bin/python3 /opt/forkdb/keeper.py\nEnvironmentFile=-/etc/keeper.env\nRestart=always\nRestartSec=2\n[Install]\nWantedBy=multi-user.target\n' > /etc/systemd/system/keeper.service
  systemctl daemon-reload; systemctl is-active -q ingester && systemctl restart ingester; systemctl enable -q keeper; systemctl restart keeper
else
  # The host installer installs the worker and VMM, but the client is a separate release artifact.
  V=$(cat boot/virtax-version)
  if ! test -x /usr/local/bin/vx || ! cmp -s boot/virtax-version /opt/forkdb/vx-version; then
    B=https://storage.googleapis.com/virtax-releases/releases/$V
    curl -fsSLO "$B/vx-linux-x86_64.tar.gz"; curl -fsSLO "$B/SHA256SUMS"
    grep ' vx-linux-x86_64.tar.gz$' SHA256SUMS | sha256sum -c
    tar xzf vx-linux-x86_64.tar.gz vx
    install -m755 vx /usr/local/bin/vx; install -m644 boot/virtax-version /opt/forkdb/vx-version
  fi
  sed "s/^VIRTAX_API_KEY/ME=w$(($1-20))\nADDR=10.10.0.$1\n&/" node.env > /etc/forkdb.env; chmod 600 /etc/forkdb.env
  printf '[Unit]\nAfter=virtax-worker.service\nStartLimitIntervalSec=0\n[Service]\nEnvironmentFile=/etc/forkdb.env\nExecStart=/usr/bin/python3 /opt/forkdb/node.py\nRestart=always\nRestartSec=1\nLimitNOFILE=65536\n[Install]\nWantedBy=multi-user.target\n' > /etc/systemd/system/node.service
  systemctl daemon-reload; systemctl enable -q node; [ -f /opt/forkdb/hold ] || systemctl restart node
fi
echo "10.10.0.$1 done"
