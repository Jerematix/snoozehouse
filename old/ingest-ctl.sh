set -e; D=/dev/disk/by-id/google-ingest; sudo blkid $D >/dev/null || sudo mkfs.ext4 -qF $D; sudo mkdir -p /ingest; mountpoint -q /ingest || sudo mount -o noatime $D /ingest; sudo chown ubuntu /ingest
[ -f ~/ingest.env ] || (umask 077; echo "INGEST_KEY=$(openssl rand -hex 24)" > ~/ingest.env)
scp -q 10.10.0.21:ingester/target/release/ingester ~/ingester.new; sudo systemctl stop ingester 2>/dev/null || true; mv ~/ingester.new ~/ingester
printf '[Unit]\nRequiresMountsFor=/ingest\n[Service]\nUser=ubuntu\nEnvironmentFile=/home/ubuntu/ingest.env\nExecStart=/home/ubuntu/ingester 10.10.0.10:8901 /ingest/log\nRestart=always\nRestartSec=0.2\n' | sudo tee /etc/systemd/system/ingester.service >/dev/null
sudo systemctl daemon-reload; sudo systemctl start ingester; sleep 1; systemctl is-active ingester; journalctl -u ingester -n 2 --no-pager -o cat
scp -q ~/ingest.env 10.10.0.20:; for w in 20 21; do ssh 10.10.0.$w "grep -q ingest.env ~/.vxenv 2>/dev/null || echo 'export \$(cat ~/ingest.env)' >> ~/.vxenv"; done
curl -s -o /dev/null -w 'without the key: %{http_code}\n' http://10.10.0.10:8901/stats
