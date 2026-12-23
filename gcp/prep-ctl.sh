set -e
sudo systemctl disable --now unattended-upgrades >/dev/null 2>&1 || true
printf '[Unit]\nAfter=network-online.target\n[Service]\nType=oneshot\nRemainAfterExit=yes\nExecStart=/bin/sh -c "ip addr replace 10.10.0.11/32 dev ens4"\n[Install]\nWantedBy=multi-user.target\n' | sudo tee /etc/systemd/system/vx-alias.service >/dev/null; sudo systemctl enable --now vx-alias
ip -4 -br addr show ens4
[ -f ~/.ssh/id_ed25519 ] || ssh-keygen -qt ed25519 -N '' -f ~/.ssh/id_ed25519
printf 'Host 10.10.0.*\n  StrictHostKeyChecking accept-new\n' > ~/.ssh/config; chmod 600 ~/.ssh/config
mkdir -p ~/vx && cd ~/vx; B=https://storage.googleapis.com/virtax-releases/latest
curl -fsSLO $B/virtax-install-linux-x86_64; curl -fsSLO $B/SHA256SUMS; grep ' virtax-install-linux-x86_64$' SHA256SUMS | sha256sum -c; install -m755 virtax-install-linux-x86_64 virtax-install
