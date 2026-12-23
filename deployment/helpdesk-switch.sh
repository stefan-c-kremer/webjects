#!/bin/bash
# Run on helpdesk as administrator. Only the two reviewed Apache configurations are accepted.
set -Eeuo pipefail
trap 'echo "Setup failed at line $LINENO (exit $?)." >&2' ERR
umask 077
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
host=helpdesk.socs.uoguelph.ca
[[ $(hostname -f) == "$host" && $EUID == 0 ]] || exit 1
cd /
image=sha256:f424ee5ad3fce0a038c876aca989c1c704afe3d57b83bc64988bb8921f291c0b
ports=/etc/apache2/ports.conf
site=/etc/apache2/sites-available/helpdesk-le-ssl.conf
backup=/srv/webjects/backups/webjects-before-443
# Older cutovers still need their original Apache configuration for rollback.
if [[ ! -e $backup && -d /var/backups/webjects-before-443 ]]; then
    backup=/var/backups/webjects-before-443
fi
prepare_backups() {
    if [[ ! -e /srv/webjects && ! -L /srv/webjects ]]; then
        install -d -m 0711 /srv/webjects
    fi
    [[ ! -L /srv/webjects && ! -L /srv/webjects/backups ]]
    [[ $(stat -c %u:%a /srv/webjects) =~ ^0:7[015][015]$ ]]
    install -d -o root -g root -m 0700 /srv/webjects/backups
}
units=/etc/systemd/system
cert=/etc/letsencrypt/live/socs.uoguelph.ca
hook=/etc/letsencrypt/renewal-hooks/deploy/webjects-course
old_data=/var/lib/webjects-course
data=/srv/webjects/course
exec 9>/run/webjects-switch.lock
flock -n 9
# Relay TLS unchanged. Only Webjects terminates TLS on the new site.
https() {
    curl --noproxy '*' --max-time 8 --silent --show-error --fail --resolve "$host:$1:127.0.0.1" "https://$host:$1/" -H "Host: $host"
}
restore() {
    trap - EXIT
    [[ -f $backup/ports.conf && -f $backup/helpdesk-le-ssl.conf ]] || exit 1
    systemctl disable --now webjects-https.socket || :
    systemctl stop webjects-https.service || :
    cp -p "$backup/ports.conf" "$ports"
    cp -p "$backup/helpdesk-le-ssl.conf" "$site"
    apache2ctl configtest && systemctl restart apache2 && https 443 >/dev/null || {
        echo "Check Apache immediately. Backups are in $backup." >&2
        exit 1
    }
    systemctl disable --now webjects-course.service || :
    echo "Restored the original Apache listeners. Webjects data and inactive unit files retained."
}
if [[ ${1:-} == storage ]]; then
    unit=$units/webjects-course.service
    [[ $(systemctl show -p ActiveState --value webjects-course.service) == inactive ]]
    [[ $(systemctl show -p ActiveState --value webjects-https.socket) == inactive ]]
    [[ -z $(docker ps -q --filter name=webjects-course) ]]
    [[ -d $old_data && ! -L $old_data && -f $old_data/course.db && ! -L $old_data/course.db ]]
    [[ ! -e $data && ! -L $data && ! -L /srv/webjects ]]
    [[ -f $unit && ! -L $unit && $(stat -c %u "$unit") == 0 ]]
    grep -Fq -- "-v $old_data:/data " "$unit"
    [[ $(findmnt -n -T /srv -o FSTYPE) == ext4 ]]
    if [[ ! -d /srv/webjects ]]; then install -d -m 0711 /srv/webjects; fi
    [[ $(stat -c %u:%a /srv/webjects) =~ ^0:7[015][015]$ ]]
    [[ $(stat -c %d "$old_data") == $(stat -c %d /srv/webjects) ]]
    [[ $(stat -c %u:%g:%a "$old_data") == 65532:65532:700 ]]
    verify_db() (
        cd "$1"
        setpriv --reuid=65532 --regid=65532 --clear-groups python3 -I - <<'PY'
import sqlite3
db = sqlite3.connect("file:course.db?mode=ro", uri=True)
if db.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
    raise SystemExit("SQLite check failed")
db.close()
PY
    )
    verify_db "$old_data"
    prepare_backups
    saved=$(mktemp -d /srv/webjects/backups/webjects-storage.XXXXXXXX)
    cp -p "$unit" "$saved/webjects-course.service"
    undo_storage() {
        trap - EXIT
        if [[ -d $data && ! -e $old_data ]]; then mv -T "$data" "$old_data"; fi
        cp -p "$saved/webjects-course.service" "$unit"
        systemctl daemon-reload
        echo "Storage change rolled back." >&2
    }
    trap 'status=$?; undo_storage; exit "$status"' EXIT
    mv -T "$old_data" "$data"
    sed -i "s|-v $old_data:/data |-v $data:/data |" "$unit"
    systemd-analyze verify "$unit"
    systemctl daemon-reload
    systemctl show -p ExecStart --value webjects-course.service | grep -F -- "$data:/data " >/dev/null
    verify_db "$data"
    trap - EXIT
    echo "Verified $data/course.db. Webjects remains stopped. Apache and ports unchanged."
    exit 0
fi
if [[ ${1:-} == repair && ! -e $data && -d $old_data ]]; then
    echo "Choose option 4 to relocate the existing database before resuming the switch."
    exit 1
fi
if [[ ${1:-} == repair ]]; then
    [[ -f $data/course.db && -f $backup/ports.conf && -f $backup/helpdesk-le-ssl.conf ]]
    cmp "$backup/ports.conf" "$ports"
    cmp "$backup/helpdesk-le-ssl.conf" "$site"
    grep -Fq "$image" "$units/webjects-course.service"
    if systemctl is-active --quiet webjects-https.socket; then exit 1; fi
    if [[ $(systemctl show -p ActiveState --value webjects-course.service) != inactive ]]; then
        systemctl stop webjects-course.service
    fi
    echo "Stopped the failed startup attempts. Reusing the existing course database."
fi
if [[ ${1:-} == rollback ]]; then restore; exit 0; fi
[[ ${1:-} == switch || ${1:-} == repair ]] || exit 2
docker image inspect "$image" >/dev/null
if [[ $1 == switch ]]; then
if [[ -e $backup || -e $data || -e $old_data || -e $hook || -e /run/webjects-course ]]; then
    echo "An earlier installation exists. Check services and $backup before reusing the database."
    exit 1
fi
if docker container inspect webjects-course >/dev/null 2>&1; then echo "Container name already in use."; exit 1; fi
for unit in webjects-course.service webjects-https.socket webjects-https.service; do
    [[ ! -e $units/$unit ]]
done
fi
[[ -z $(ss -H -ltn '( sport = :8443 or sport = :9443 )') ]]
[[ -x /lib/systemd/systemd-socket-proxyd && -r $cert/fullchain.pem && -r $cert/privkey.pem ]]
echo "9d2d53be30cbb4c42af6b25458077db5b5ad1be4f5810fa2fee4a1d53ac604a2  $ports" | sha256sum -c -
echo "6f706c7a3302c8e5be2db40b841ef6398972e3df6e7987b4e027e0a5f8bb2e2c  $site" | sha256sum -c -
apache2ctl configtest
https 443 >/dev/null
[[ $(findmnt -n -T /srv -o FSTYPE) == ext4 ]]
if getent passwd 65532 >/dev/null || getent group 65532 >/dev/null; then
    echo "Container identity is already used on the host. Review ownership before continuing."
    exit 1
fi
if [[ $1 == switch ]]; then
echo "Legacy Helpdesk will be accessible through SSH on loopback port 8443."
echo "Confirm VPN restrictions on 443, local storage, and approval to use the existing TLS key and university LDAP."
read -r -p 'Type VPN-READY only if confirmed, or press Return to stop: ' ok
[[ $ok == VPN-READY ]]
read -r -p 'Course title [Webjects Helpdesk]: ' title
read -r -p 'Initial instructor Central Login [skremer]: ' owner
owner=${owner:-skremer}
[[ $owner =~ ^[a-z0-9][a-z0-9._-]{0,63}$ ]]
prepare_backups
install -d -m 700 "$backup"
cp -p "$ports" "$site" "$backup/"
install -d -m 700 -o 65532 -g 65532 "$data"
printf '%s\n%s\n' "${title:-Webjects Helpdesk}" "$owner" | docker run --rm -i --network none --cap-drop ALL --security-opt=no-new-privileges --read-only --tmpfs /tmp:mode=1777 -v "$data:/data" "$image" /data/course.db --auth ldap --init
fi
cat >"$units/webjects-course.service" <<EOF
[Unit]
Description=Webjects Helpdesk HTTPS on loopback
Requires=docker.service
After=docker.service network-online.target
StartLimitIntervalSec=120
StartLimitBurst=3
[Service]
RuntimeDirectory=webjects-course
RuntimeDirectoryMode=0700
ExecStartPre=/usr/bin/install -m 0400 -o 65532 $cert/fullchain.pem /run/webjects-course/chain.pem
ExecStartPre=/usr/bin/install -m 0400 -o 65532 $cert/privkey.pem /run/webjects-course/key.pem
ExecStart=/usr/bin/docker run --rm --stop-signal SIGINT --name webjects-course --network host --cap-drop ALL --security-opt=no-new-privileges --read-only --tmpfs /tmp:mode=1777 -v $data:/data --mount type=bind,src=/run/webjects-course/chain.pem,dst=/tls/chain.pem,readonly --mount type=bind,src=/run/webjects-course/key.pem,dst=/tls/key.pem,readonly $image /data/course.db --auth ldap --origin https://$host --port 9443 --cert /tls/chain.pem --key /tls/key.pem
ExecStop=/usr/bin/docker stop webjects-course
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
EOF
cat >"$units/webjects-https.socket" <<'EOF'
[Unit]
Description=Webjects HTTPS listener
[Socket]
ListenStream=443
[Install]
WantedBy=sockets.target
EOF
cat >"$units/webjects-https.service" <<'EOF'
[Unit]
Description=Forward encrypted Webjects connections
Wants=webjects-course.service
After=webjects-course.service
[Service]
DynamicUser=yes
NoNewPrivileges=yes
ExecStart=/lib/systemd/systemd-socket-proxyd 127.0.0.1:9443
EOF
chmod 644 "$units"/webjects-{course.service,https.service,https.socket}
systemctl daemon-reload
systemd-analyze verify "$units"/webjects-{course.service,https.service,https.socket}
trap 'status=$?; systemctl stop webjects-course.service || :; echo "Staging stopped. Apache unchanged."; exit "$status"' EXIT
if systemctl is-failed --quiet webjects-course.service; then
    systemctl reset-failed webjects-course.service
fi
echo "Starting Webjects for the private HTTPS check..."
if ! systemctl start webjects-course.service; then
    journalctl -q -u webjects-course.service -n 18 --no-pager
    exit 1
fi
for i in {1..25}; do
    if https 9443 2>/dev/null | grep -q 'course.js'; then break; fi
    sleep 1
done
if ! https 9443 | grep -q 'course.js'; then
    journalctl -q -u webjects-course.service -n 18 --no-pager
    exit 1
fi
cat >"$hook" <<'EOF'
#!/bin/sh
if [ "$RENEWED_LINEAGE" = /etc/letsencrypt/live/socs.uoguelph.ca ] && systemctl is-active --quiet webjects-course.service; then
    systemctl restart webjects-course.service
fi
EOF
chmod 700 "$hook"
echo "Webjects passed its private HTTPS check. Continuing with the legacy site on 8443."
trap 'status=$?; restore; exit "$status"' EXIT
printf '\nListen 127.0.0.1:8443 https\n' >>"$ports"
sed -i 's/<VirtualHost \*:443>/<VirtualHost *:443 127.0.0.1:8443>/' "$site"
apache2ctl configtest
systemctl reload apache2
sleep 2
https 8443 | grep -i '<html' >/dev/null
[[ $(ss -H -ltn 'sport = :8443' | awk '{print $4}') == 127.0.0.1:8443 ]]
echo "Checking legacy HTTPS through the Mac's SSH tunnel..."
[[ $0 =~ ^/tmp/webjects-switch\.[a-zA-Z0-9]+$ ]]
for i in {1..60}; do
    if [[ -f $0.verified ]]; then break; fi
    sleep 1
done
if [[ ! -f $0.verified ]]; then
    echo "Tunnel verification timed out. Restoring Apache."
    exit 1
fi
echo "Tunnel verified. Moving Webjects to 443."
sed -i -E '/^[[:space:]]*Listen[[:space:]]+443[[:space:]]*$/d' "$ports"
sed -i 's/<VirtualHost \*:443 127\.0\.0\.1:8443>/<VirtualHost 127.0.0.1:8443>/' "$site"
apache2ctl configtest
systemctl restart apache2
systemctl enable --now webjects-course.service webjects-https.socket
https 443 | grep -q 'course.js'
[[ $(ss -H -ltn 'sport = :8443' | awk '{print $4}') == 127.0.0.1:8443 ]]
https 8443 | grep -i '<html' >/dev/null
curl --noproxy '*' -sSI --resolve "$host:80:127.0.0.1" "http://$host/" | grep -Fi "Location: https://$host/" >/dev/null
trap - EXIT
echo "Webjects is on 443, legacy Helpdesk on SSH-only 8443, HTTP redirects to HTTPS."
