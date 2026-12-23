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
cd "$(dirname "$0")"
source ./helpdesk-ssh.sh
(cd ../dist && shasum -a 256 -c Webjects-Server.sha256)
tag=webjects-course:dev-$(cut -c1-12 ../dist/Webjects-Server.sha256)
opts=(-o StrictHostKeyChecking=yes -o ControlPath=none -o ServerAliveInterval=15)
image=$(helpdesk_ssh -T "${opts[@]}" helpdesk "docker image inspect --format '{{.Id}}' $tag")
[[ $image =~ ^sha256:[0-9a-f]{64}$ ]]
echo "Install academic-002 and grant welcome page publishing to skremer."
echo "This backs up and briefly restarts Helpdesk. Sign in again after completion."
echo "Enter sudo credentials here. After authorization the server completes the update independently."
payload=$(base64 < update-welcome.sh | tr -d '\n')
unit=webjects-welcome-$(date +%s)
helpdesk_ssh -t "${opts[@]}" helpdesk "sudo systemd-run --wait --collect --unit=$unit /bin/bash -c 'set -o pipefail; echo $payload | base64 -d | /bin/bash -s -- $image'; rc=\$?; sudo journalctl --no-pager -u $unit -n 16; exit \$rc"
curl -fsS --max-time 10 https://helpdesk.socs.uoguelph.ca/ | grep -F '<template id="welcome">' >/dev/null
echo "Verified HTTPS. Sign in again and choose Developer Mode → Welcome page."
