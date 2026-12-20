#!/bin/sh
set -eu
cd "$(dirname "$0")"
# Finder's default PATH may only contain Apple's command-line tools.
for python in /Library/Frameworks/Python.framework/Versions/Current/bin/python3 /opt/homebrew/bin/python3 /usr/local/bin/python3 python3; do
    if "$python" -c 'import sys; sys.exit(sys.version_info < (3,11))' 2>/dev/null; then
        exec "$python" -B -m webjects --open
    fi
done
echo "Webjects requires Python 3.11 or newer." >&2
exit 1
