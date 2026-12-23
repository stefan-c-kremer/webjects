#!/bin/bash
# Host administrator step. The current Apache and systemd socket settings stay intact.
set -Eeuo pipefail
trap 'printf "Helpdesk installation failed at enable-developer.sh line %s.\n" "$LINENO" >&2' ERR
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
cd /
host=helpdesk.socs.uoguelph.ca
[[ $EUID == 0 && $(hostname -f) == "$host" ]]
image=$1
[[ $image =~ ^sha256:[0-9a-f]{64}$ ]]
docker image inspect "$image" >/dev/null
exec 9>/run/webjects-switch.lock
flock -n 9
root=/srv/webjects
data=$root/course
unit=/etc/systemd/system/webjects-course.service
worker=webjects-desktop-skremer
drop=$unit.d/50-developer.conf
[[ -f $data/course.db && -f $unit && ! -L $data && ! -L $root ]]
systemctl is-active --quiet webjects-course.service
systemctl is-active --quiet webjects-https.socket
if [[ -e $drop ]]; then
    echo "An existing Developer Mode installation was found. No changes made."
    exit 1
fi
grep -qF -- "-v $data:/data " "$unit"
grep -qF -- " --port 9443 " "$unit"
[[ $(grep -c '^ExecStart=' "$unit") == 1 ]]
for dir in "$root/workspaces" "$root/bridge" "$root/workspaces/skremer" "$root/bridge/skremer"; do
    [[ ! -L $dir ]]
done
install -d -m 0711 "$root/workspaces" "$root/bridge"
install -d -m 0700 -o 65532 -g 65532 "$root/workspaces/skremer" "$root/bridge/skremer"
install -d -m 0755 "$unit.d"
cat >"/etc/systemd/system/$worker.service" <<EOF
[Unit]
Description=Private Webjects development workspace for skremer
Requires=docker.service
After=docker.service
StartLimitIntervalSec=120
StartLimitBurst=3
[Service]
ExecStart=/usr/bin/docker run --rm --name $worker --network none --read-only --cap-drop ALL --security-opt=no-new-privileges --memory 384m --pids-limit 48 --cpus 1 --tmpfs /tmp:mode=1777,size=64m --mount type=bind,src=$root/workspaces/skremer,dst=/workspace --mount type=bind,src=$root/bridge/skremer,dst=/link --entrypoint python $image -B -m webjects.desktop_worker skremer /workspace/image /link
ExecStop=/usr/bin/docker stop -t 4 $worker
Restart=always
RestartSec=4
EOF
chmod 644 "/etc/systemd/system/$worker.service"
systemctl daemon-reload
systemd-analyze verify "/etc/systemd/system/$worker.service"
stop_worker() {
    systemctl stop "$worker.service" || :
}
trap 'status=$?; stop_worker; exit "$status"' EXIT
echo "Checking the private desktop worker."
systemctl restart "$worker.service"
for i in {1..20}; do
    if [[ -S $root/bridge/skremer/desktop.sock ]] && docker exec "$worker" python -B -c 'import socket; s=socket.socket(socket.AF_UNIX); s.settimeout(3); s.connect("/link/desktop.sock"); s.sendall(b"null\n"); assert b"view" in s.recv(1024)' 2>/dev/null; then break; fi
    sleep 1
done
docker run --rm --network none --cap-drop ALL --read-only --security-opt=no-new-privileges \
    -v "$root/bridge:/bridge:ro" --entrypoint python "$image" -B -c \
    'from webjects.developer import interact; assert "view" in interact("/bridge","skremer",None); print("Private Workspace ready")'
# Update the original command only if its expected image and arguments match.
original=$(grep '^ExecStart=' "$unit")
updated=$(printf '%s\n' "$original" | sed -E "s| sha256:[0-9a-f]{64} /data/course.db | -v $root/bridge:/bridge:ro $image /data/course.db --workspaces /bridge |")
[[ $updated == *" $image /data/course.db --workspaces /bridge "* ]]
[[ ! -L /srv/webjects && ! -L /srv/webjects/backups ]]
[[ $(stat -c %u:%a /srv/webjects) =~ ^0:7[015][015]$ ]]
install -d -o root -g root -m 0700 /srv/webjects/backups
saved=$(mktemp -d /srv/webjects/backups/webjects-developer.XXXXXXXX)
echo "Offline backup at $saved"
health() {
    curl -fsS --noproxy '*' --max-time 5 --resolve "$host:443:127.0.0.1" "https://$host/" | grep -F 'course.js' >/dev/null
}
health
rollback() {
    trap - EXIT
    echo "Restoring the previous runtime. Image backup retained in $saved." >&2
    systemctl stop webjects-course.service || :
    if [[ -e $drop ]]; then mv "$drop" "$saved/failed.conf"; fi
    systemctl daemon-reload
    systemctl start webjects-course.service
    stop_worker
}
trap 'status=$?; rollback; exit "$status"' EXIT
systemctl stop webjects-course.service
cp -a "$data/course.db" "$saved/"
for suffix in -wal -shm -journal; do
    if [[ -f $data/course.db$suffix ]]; then cp -a "$data/course.db$suffix" "$saved/"; fi
done
docker run --rm --network none --read-only --tmpfs /tmp:mode=1777 --security-opt=no-new-privileges --cap-drop ALL \
    -v "$data:/data" --entrypoint python "$image" -B -m webjects.developer /data/course.db grant skremer
printf '[Unit]\nWants=%s.service\nAfter=%s.service\n[Service]\nExecStart=\n%s\n' "$worker" "$worker" "$updated" > "$drop"
chmod 644 "$drop"
systemctl daemon-reload
systemd-analyze verify "$unit"
systemctl start webjects-course.service
for i in {1..25}; do if health 2>/dev/null; then break; fi; sleep 1; done
health
[[ $(docker inspect -f '{{.Image}}' webjects-course) == "$image" ]]
docker exec webjects-course python -B -c 'from webjects import Storage; from webjects.developer import member,interact
with Storage("/data/course.db",readonly=True) as db:
    assert member(db,"skremer")
    assert "view" in interact("/bridge","skremer",None)'
[[ $(curl -sS --max-time 8 --noproxy '*' --resolve "$host:443:127.0.0.1" -o /dev/null -w '%{http_code}' "https://$host/developer/style.css") == 401 ]]
curl -fsS --max-time 8 --noproxy '*' --resolve "$host:443:127.0.0.1" "https://$host/course.js" | grep -F 'Developer Mode' >/dev/null
trap - EXIT
echo "Verified Developer Mode for skremer. Sign in again at https://$host/"
