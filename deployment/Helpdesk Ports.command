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
set -euo pipefail
cd "$(dirname "$0")"
source ./helpdesk-ssh.sh
source ./tunnel.sh
if [[ ${1:-} == repair ]]; then
  mode=repair
else
echo 'Target: helpdesk.socs.uoguelph.ca via your existing helpdesk SSH configuration.'
echo '1. Stage the course, check legacy access on 8443 and switch Webjects to 443.'
echo '2. Restore the original Apache listeners from the cutover backup.'
echo '3. Repair the failed Webjects startup and resume the switch using the existing database.'
echo '4. Move only the stopped Webjects data to /srv/webjects/course. Leave Apache and ports unchanged.'
read -r -p 'Choose 1, 2, 3 or 4, or press Return to cancel: ' choice
case $choice in
  1) mode=switch ;;
  2) mode=rollback ;;
  3) mode=repair ;;
  4) mode=storage ;;
  *) exit 0 ;;
esac
fi
local_check=yes
if [[ $mode == repair || $mode == switch ]]; then
  while ! curl -fsS --connect-timeout 5 --max-time 10 -o /dev/null "https://$host/"; do
    echo 'This Mac cannot reach the existing Helpdesk directly. SSH access alone cannot verify the VPN route.'
    read -r -p 'Connect the VPN and press Return to retry, enter OTHER to verify from another VPN device, or q to cancel: ' retry
    [[ $retry != q ]] || exit 0
    if [[ $retry == OTHER ]]; then local_check=no; break; fi
  done
fi
if [[ $mode == repair || $mode == switch ]]; then
  open_tunnel
  trap close_tunnel EXIT
fi
remote=$(helpdesk_ssh "${opts[@]}" helpdesk 'set -e; test "$(hostname -f)" = helpdesk.socs.uoguelph.ca; umask 077; f=$(mktemp /tmp/webjects-switch.XXXXXXXXXX); cat > "$f"; bash -n "$f"; echo "$f"' < helpdesk-switch.sh)
[[ $remote =~ ^/tmp/webjects-switch\.[a-zA-Z0-9]+$ ]] || exit 1
digest=$(shasum -a 256 helpdesk-switch.sh | cut -d' ' -f1)
if [[ $mode == repair || $mode == switch ]]; then
  (
    for i in {1..600}; do
      if legacy_check 2>/dev/null; then
        helpdesk_ssh "${opts[@]}" -S "$work/socket" helpdesk "test -f $remote && (umask 077; set -C; : > $remote.verified)"
        exit
      fi
      sleep 1
    done
  ) </dev/null &
  watcher=$!
  trap 'kill "$watcher" 2>/dev/null || :; close_tunnel' EXIT
fi
helpdesk_ssh -t "${opts[@]}" helpdesk "trap 'unlink $remote; if test -f $remote.verified; then unlink $remote.verified; fi' EXIT; echo '$digest  $remote' | sha256sum -c - && sudo /bin/bash $remote $mode"
if [[ $mode == repair || $mode == switch ]]; then
  wait "$watcher"
  trap close_tunnel EXIT
  legacy_check
  if [[ $local_check == yes ]]; then
    curl -fsS --max-time 10 "https://$host/" | grep -F 'course.js' >/dev/null
    echo "Verified Webjects and the legacy tunnel from this Mac."
  fi
  echo "Use Legacy Helpdesk.command to reconnect to the old site."
fi
