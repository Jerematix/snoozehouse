#!/bin/bash
# the worker's own disk: a local SSD, empty again after every stop. A service of its own, since virtax must not start before it is mounted
cat > /usr/local/sbin/worker-disk <<'S'
#!/bin/bash
D=/dev/disk/by-id/google-local-nvme-ssd-0; M=/var/lib/virtax/storage; mkdir -p $M; mountpoint -q $M && exit 0
for i in $(seq 60); do [ -e $D ] && break; sleep .5; done
blkid $D || mkfs.ext4 -qF -E nodiscard $D; mount -o noatime,discard $D $M
S
chmod 755 /usr/local/sbin/worker-disk
printf '[Unit]\nBefore=virtax-storage.service virtax-worker.service\n[Service]\nType=oneshot\nRemainAfterExit=yes\nExecStart=/usr/local/sbin/worker-disk\n[Install]\nWantedBy=multi-user.target\nRequiredBy=virtax-storage.service\n' > /etc/systemd/system/worker-disk.service
systemctl daemon-reload; systemctl enable worker-disk; mountpoint -q /var/lib/virtax/storage || systemctl start worker-disk
echo net.ipv4.conf.all.rp_filter=2 > /etc/sysctl.d/61-rp-filter.conf; sysctl -w net.ipv4.conf.all.rp_filter=2
systemctl disable --now unattended-upgrades apt-daily.timer apt-daily-upgrade.timer
exit 0
