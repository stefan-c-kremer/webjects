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
for python in .venv/bin/python /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
    if "$python" -c 'import sys; sys.exit(sys.version_info < (3,11))' 2>/dev/null; then
        if ! "$python" -c 'import waitress, cryptography' 2>/dev/null; then
            echo "Setting up Webjects in a local Python environment..."
            if [ ! -x .venv/bin/python ]; then
                "$python" -m venv .venv
            fi
            .venv/bin/python -m pip install -r requirements.txt
            python=.venv/bin/python
        fi
        set -- .webjects-images --library --open
        if [ -f .working/.webjects-tls/loopback.crt ] && [ -f .working/.webjects-tls/loopback.key ]; then
            set -- "$@" --cert .working/.webjects-tls/loopback.crt --key .working/.webjects-tls/loopback.key
        fi
        exec "$python" -B -m webjects "$@"
    fi
done
echo "Install Python 3.11 or newer from python.org, then reopen Webjects Images."
exit 1
