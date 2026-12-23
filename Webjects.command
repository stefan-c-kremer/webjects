#!/bin/sh
# Run cleanup in the child before pausing, including after an error or Ctrl-C.
if [ -t 0 ] && [ "${WEBJECTS_LAUNCH_CHILD:-}" != 1 ]; then
    trap ':' INT
    code=0
    WEBJECTS_LAUNCH_CHILD=1 /bin/sh "$0" "$@" || code=$?
    if [ "$code" -eq 0 ]; then
        printf '\nFinished. '
    else
        printf '\nStopped with exit status %s. Review the messages above. ' "$code"
    fi
    printf 'Press Return to close this window. '
    IFS= read -r answer || :
    exit "$code"
fi
set -eu
cd "$(dirname "$0")"
# Finder's default PATH may only contain Apple's command-line tools.
for python in .venv/bin/python /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
    if "$python" -c 'import waitress, cryptography, sys; sys.exit(sys.version_info < (3,11))' 2>/dev/null; then
        exec "$python" -B -m webjects --open
    fi
done
echo "Webjects requires Python 3.11 or newer and the packages in requirements.txt." >&2
exit 1
