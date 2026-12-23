#!/usr/bin/env bash
# Receives input files via an SSH pipe, in a private temporary directory.
set -euo pipefail
umask 077
cd /
export DEBIAN_FRONTEND=noninteractive
apt-get update -q
apt-get install -qy restic python3
install -d -m 700 /etc/groma
install -m 600 "$1/backup.env" /etc/groma/backup.env
install -m 700 "$1/backup.py" /usr/local/sbin/groma-backup
if [[ -f "$1/data.json" ]]; then
  apt-get install -qy postgresql mariadb-server
  python3 "$1/databases.py" < "$1/data.json"
else
  install -m 600 "$1/sqlite.json" /etc/groma/sqlite.json
fi
cat >/etc/systemd/system/groma-backup.service <<'UNIT'
[Unit]
Description=Groma encrypted database backups
[Service]
Type=oneshot
EnvironmentFile=/etc/groma/backup.env
ExecStart=/usr/bin/python3 /usr/local/sbin/groma-backup
PrivateTmp=yes
UNIT
cat >/etc/systemd/system/groma-backup.timer <<'UNIT'
[Unit]
Description=Nightly Groma backups
[Timer]
OnCalendar=*-*-* 02:00:00 UTC
RandomizedDelaySec=900
Persistent=true
[Install]
WantedBy=timers.target
UNIT
systemctl daemon-reload
systemctl enable --now groma-backup.timer
systemctl start groma-backup.service
