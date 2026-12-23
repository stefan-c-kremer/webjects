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
source ./tunnel.sh
chrome='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
test -x "$chrome"
open_tunnel
trap close_tunnel EXIT
if ! legacy_check; then
    echo "Legacy Helpdesk did not answer on the SSH tunnel. Check the server configuration."
    exit 1
fi
echo "Keep this Terminal window open. Quit this separate Chrome instance to close the tunnel."
echo "If the course list is empty, use your usual course path after :8443/."
profile=$(mktemp -d /tmp/webjects-legacy.XXXXXXXX)
trap 'close_tunnel; /usr/bin/python3 -I -c "import shutil,sys;shutil.rmtree(sys.argv[1])" "$profile"' EXIT
"$chrome" --user-data-dir="$profile" --no-first-run --no-default-browser-check --disable-sync \
    --incognito --host-resolver-rules="MAP $host:8443 127.0.0.1:8443" \
    --proxy-bypass-list="$host" "https://$host:8443/"
