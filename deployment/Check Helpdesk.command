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
d="$HOME/.ssh/webjects-deploy"
mkdir -p -m 700 "$d"
opts=(-o StrictHostKeyChecking=yes -S "$d/link")
echo 'Connect to restore Helpdesk. Enter SSH and sudo passwords only at their prompts.'
if ! ssh "${opts[@]}" -O check helpdesk 2>/dev/null; then
    ssh "${opts[@]}" -o ServerAliveInterval=30 -o ControlPersist=10m -fMN helpdesk
fi
umask 077
log=$(mktemp /tmp/webjects-startup.XXXXXXXX)
echo "Startup diagnostics in $log"
helpdesk_ssh -t "${opts[@]}" helpdesk 'set -e
cd /srv
test "$(hostname -f)" = helpdesk.socs.uoguelph.ca
sudo -v
if ! systemctl is-active --quiet webjects-course; then
    sudo systemctl reset-failed webjects-course
    sudo systemctl start webjects-course
    sleep 3
fi
sudo journalctl -u webjects-course -n 90 -q --no-pager -o cat | grep -Ei "(Error|failed|exception|denied|missing|cannot|no such|unavailable|invalid|traceback|unable|^  File )" | tail -25
systemctl is-active webjects-course' | tee "$log"
