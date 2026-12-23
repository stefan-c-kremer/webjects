#!/bin/bash
# Run cleanup in the child before pausing, including after an error or Ctrl-C.
if [ -t 0 ] && [ "${WEBJECTS_LAUNCH_CHILD:-}" != 1 ]; then
    trap ':' INT
    code=0
    WEBJECTS_LAUNCH_CHILD=1 /bin/bash "$0" "$@" || code=$?
    if [ "$code" -eq 0 ]; then
        printf '\nFinished. '
    else
        printf '\nStopped with exit status %s. Review the messages above. ' "$code"
    fi
    printf 'Press Return to close this window. '
    IFS= read -r answer || :
    exit "$code"
fi
set -Eeuo pipefail
stage="checking the release"
trap 'printf "Installer failed while %s (line %s).\n" "$stage" "$LINENO" >&2' ERR
cd "$(dirname "$0")"
source ./helpdesk-ssh.sh
echo 'Install the academic-006 extension and special consideration tools.'
echo 'The update adds extension and special consideration tools and briefly restarts Webjects. Enter credentials only here.'
(cd ../dist && shasum -a 256 -c Webjects-Server.sha256)
log=$(mktemp /tmp/webjects-requests-status.XXXXXXXX)
echo "Deployment progress saved in $log"
trap 'printf "Stopped during %s on line %s.\n" "$stage" "$LINENO" | tee -a "$log" >&2' ERR
stage="connecting to Helpdesk"
d="$HOME/.ssh/webjects-deploy"
mkdir -p -m 700 "$d"
[[ -O $d && ! -L $d ]]
opts=(-o StrictHostKeyChecking=yes -S "$d/link")
if ! ssh "${opts[@]}" -O check helpdesk 2>/dev/null; then
    opts=(-o StrictHostKeyChecking=yes -S "$d/install-$$")
    ssh "${opts[@]}" -o ServerAliveInterval=30 -fMN helpdesk
    trap 'ssh "${opts[@]}" -O exit helpdesk || :' EXIT
fi
opts+=(-o BatchMode=yes)
[[ $(helpdesk_ssh "${opts[@]}" helpdesk 'hostname -f') == helpdesk.socs.uoguelph.ca ]]
stage="building private requests"
echo "$stage" >> "$log"
base=webjects-course:discussions-3c0cb308846f
old=$(helpdesk_ssh "${opts[@]}" helpdesk "docker image inspect --format '{{.Id}}' $base")
[[ $old =~ ^sha256:[0-9a-f]{64}$ ]]
[[ $(helpdesk_ssh "${opts[@]}" helpdesk "docker inspect --format '{{.Image}}' webjects-course") == "$old" ]]
tag=webjects-course:requests-$(cut -c1-12 ../dist/Webjects-Server.sha256)
build_content() (
tmp=$(mktemp -d)
trap 'unlink "$tmp/Dockerfile"; rmdir "$tmp"' EXIT
printf 'FROM %s AS unpack\nUSER root\nCOPY Webjects-Server.zip /tmp/\nRUN python -m zipfile -e /tmp/Webjects-Server.zip /tmp/release\nFROM %s\nCOPY --from=unpack /tmp/release/Webjects-Server/ /opt/Webjects-Server/\n' "$base" "$base" > "$tmp/Dockerfile"
COPYFILE_DISABLE=1 tar -cf - -C "$tmp" Dockerfile -C "$PWD/../dist" Webjects-Server.zip | helpdesk_ssh -T "${opts[@]}" helpdesk "set -- '$tag'; $(cat docker-build.sh)"
)
build_content
image=$(helpdesk_ssh "${opts[@]}" helpdesk "docker image inspect --format '{{.Id}}' $tag")
[[ $image =~ ^sha256:[0-9a-f]{64}$ ]]
stage="activating the content update"
echo "$stage" >> "$log"
echo "Enter your sudo password when prompted."
payload=$(base64 < update-welcome.sh | tr -d '\n')
unit=webjects-requests-$(date +%s)
if [[ ${ENABLE_SERVER_ADMIN:-0} == 1 ]]; then
    supervisor=$(base64 < supervisor.py | tr -d '\n')
    digest=$(shasum -a 256 supervisor.py | cut -d' ' -f1)
    setup=$(base64 < install-supervisor.sh | tr -d '\n')
    payload=$(printf 'set -eo pipefail\necho %s | base64 -d | /bin/bash -s -- %s requests\necho %s | base64 -d | /bin/bash -s -- %s %s %s\n' "$payload" "$image" "$setup" "$image" "$supervisor" "$digest" | base64 | tr -d '\n')
fi
helpdesk_ssh -t "${opts[@]}" helpdesk "sudo systemd-run --wait --collect --unit=$unit /bin/bash -c 'set -o pipefail; echo $payload | base64 -d | /bin/bash -s -- $image requests'; rc=\$?; exit \$rc" || {
    helpdesk_ssh -t "${opts[@]}" helpdesk "sudo journalctl --no-pager -u $unit -n 16"
    exit 1
}
echo "Service updated" >> "$log"
stage="verifying the live application files"
helpdesk_ssh -T "${opts[@]}" helpdesk 'docker exec webjects-course sha256sum webjects/consideration.py webjects/discussions.py webjects/course.css webjects/classlist.py webjects/course.py webjects/course.js webjects/welcome.py webjects/developer.js webjects/desktop_worker.py images/academic-006/index.html images/academic-006/desktop.js' > "$log.files"
(cd .. && shasum -a 256 -c "$log.files")
echo "Live files verified" >> "$log"
curl -fsS --max-time 10 https://helpdesk.socs.uoguelph.ca/ | grep -F '<template id="welcome">' >/dev/null
echo "Verified HTTPS. Extension and consideration tools are installed. Reload Helpdesk."
