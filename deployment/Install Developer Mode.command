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
echo 'Install Webjects Developer Mode on helpdesk.socs.uoguelph.ca for skremer.'
echo 'This builds the server, tests the private worker and briefly restarts Webjects. Enter credentials only here.'
(cd ../dist && shasum -a 256 -c Webjects-Server.sha256)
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
tag=webjects-course:dev-$(cut -c1-12 ../dist/Webjects-Server.sha256)
stage="building the Docker image"
echo "Building $tag"
COPYFILE_DISABLE=1 tar -cf - -C "$PWD" Dockerfile -C "$PWD/../dist" Webjects-Server.zip | helpdesk_ssh -T "${opts[@]}" helpdesk "set -- '$tag'; $(cat docker-build.sh)"
image=$(helpdesk_ssh "${opts[@]}" helpdesk "docker image inspect --format '{{.Id}}' $tag")
[[ $image =~ ^sha256:[0-9a-f]{64}$ ]]
stage="transferring the installer"
remote=$(helpdesk_ssh -T "${opts[@]}" helpdesk 'set -e; umask 077; file=$(mktemp /tmp/webjects-developer.XXXXXXXXXX); cat > "$file"; bash -n "$file"; echo "$file"' <enable-developer.sh)
[[ $remote =~ ^/tmp/webjects-developer\.[a-zA-Z0-9]+$ ]]
digest=$(shasum -a 256 enable-developer.sh | cut -d' ' -f1)
stage="activating Developer Mode on Helpdesk"
echo "Enter the Helpdesk sudo password if prompted."
helpdesk_ssh -t "${opts[@]}" helpdesk "trap 'unlink $remote' EXIT; echo '$digest  $remote' | sha256sum -c - && sudo /bin/bash $remote $image"
