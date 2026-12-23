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
echo 'Resume the installed Helpdesk service. Enter your sudo password when prompted.'
helpdesk_ssh -t -o StrictHostKeyChecking=yes -o ControlPath=none -o ServerAliveInterval=15 helpdesk '
set -e
test "$(hostname -f)" = helpdesk.socs.uoguelph.ca
test -f /etc/systemd/system/webjects-course.service.d/50-developer.conf
sudo systemctl daemon-reload
sudo systemctl start webjects-course.service
systemctl is-active webjects-course.service webjects-desktop-skremer.service
'
host=https://helpdesk.socs.uoguelph.ca
for i in {1..20}; do
    if curl -fs --max-time 4 "$host/course.js" | grep -F "Developer Mode" >/dev/null &&
        [[ $(curl -sS --max-time 5 -o /dev/null -w "%{http_code}" "$host/developer/style.css") == 401 ]]; then
        echo "Developer Mode is serving HTTPS. Sign in again at $host/"
        exit 0
    fi
    sleep 1
done
echo 'HTTPS verification failed.'
exit 1
