#!/bin/bash
# Run only from the explicit administration installer after the release health check.
set -Eeuo pipefail
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
[[ $EUID == 0 && $(hostname -f) == helpdesk.socs.uoguelph.ca ]]
exec 9>/run/webjects-switch.lock
flock -n 9
image=$(docker inspect -f '{{.Image}}' webjects-course)
[[ $image == "$1" && $image =~ ^sha256:[0-9a-f]{64}$ ]]
[[ $(docker inspect -f '{{.Image}}' webjects-desktop-skremer) == "$image" ]]
docker exec webjects-course python -B -c 'from webjects import developer, administration
assert developer.STARTER.name=="academic-006" and hasattr(developer,"set_administrator")'
root=/srv/webjects
state=$root/administration
for dir in "$root" "$root/bridge" "$root/backups" "$root/backups/managed" "$state" "$state/sources"; do
    [[ ! -L $dir ]]
    if [[ -e $dir ]]; then
        [[ -d $dir && $(stat -c %u:%a "$dir") =~ ^0:7[015][015]$ ]]
    fi
done
install -d -m 0700 -o root -g root "$state" "$state/sources" "$root/backups/managed"
temp=$(mktemp "$state/supervisor.XXXXXX")
printf '%s' "$2" | base64 -d > "$temp"
[[ $(sha256sum "$temp" | cut -d' ' -f1) == "$3" ]]
python3 -I -B -c 'import sys; compile(open(sys.argv[1]).read(),"supervisor.py","exec")' "$temp"
mv -f "$temp" "$state/supervisor.py"
python3 -I -B - "$state/releases.json" "$image" <<'PY'
import json,sys
from pathlib import Path
path=Path(sys.argv[1])
items=json.loads(path.read_text()) if path.exists() else {}
items["academic-006"]=sys.argv[2]
path.write_text(json.dumps(items))
PY
unit=/etc/systemd/system/webjects-administration.service
cat > "$unit" <<'UNIT'
[Unit]
Description=Webjects restricted server administration
After=docker.service
Requires=docker.service
[Service]
ExecStart=/usr/bin/python3 -I -B /srv/webjects/administration/supervisor.py
Restart=on-failure
UMask=0077
NoNewPrivileges=true
PrivateTmp=true
ProtectHome=true
ProtectSystem=strict
ReadWritePaths=/srv/webjects/administration /srv/webjects/backups/managed /srv/webjects/bridge /etc/systemd/system /run
TimeoutStopSec=900
[Install]
WantedBy=multi-user.target
UNIT
chmod 0644 "$unit"
systemd-analyze verify "$unit"
systemctl daemon-reload
systemctl enable webjects-administration.service
systemctl restart webjects-administration.service
for i in {1..20}; do
    if [[ -S $root/bridge/administration.sock ]] && systemctl is-active --quiet webjects-administration; then break; fi
    sleep 1
done
[[ -S $root/bridge/administration.sock ]]
systemctl is-active --quiet webjects-administration
docker exec webjects-course python -B -m webjects.developer /data/course.db grant-admin skremer
echo "Server Administration enabled for skremer. Sign in again to use it."
