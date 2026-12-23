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
echo "This installs academic-006, a separate management service and the skremer server administrator grant."
echo "Only run on Helpdesk with academic-005. This will sign skremer out."
export ENABLE_SERVER_ADMIN=1
export WEBJECTS_LAUNCH_CHILD=1
exec /bin/bash "./Install Requests.command"
