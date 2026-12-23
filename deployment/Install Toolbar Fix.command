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
echo 'Fix the Welcome page and Sign out buttons on Helpdesk.'
echo 'The update changes only the stylesheet and briefly restarts Webjects. Enter credentials only here.'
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
stage="building the stylesheet update"
old=sha256:e36e1fb25717c0d29715a9601d402e302010a15be7ca1e195982322671d81fde
base=webjects-course:dev-8dd0adbc4e7f
[[ $(helpdesk_ssh "${opts[@]}" helpdesk "docker image inspect --format '{{.Id}}' $base") == "$old" ]]
tag=webjects-course:toolbar-$(cut -c1-12 ../dist/Webjects-Server.sha256)
build_toolbar() (
tmp=$(mktemp -d)
trap 'for file in "$tmp/style.css" "$tmp/Dockerfile"; do if [[ -f $file ]]; then unlink "$file"; fi; done; rmdir "$tmp"' EXIT
unzip -p ../dist/Webjects-Server.zip Webjects-Server/images/academic-002/style.css > "$tmp/style.css"
grep -F '.top>button:not(#help){color:#162842' "$tmp/style.css" >/dev/null
chmod 644 "$tmp/style.css"
printf 'FROM %s\nCOPY style.css /opt/Webjects-Server/images/academic-002/style.css\n' "$base" > "$tmp/Dockerfile"
COPYFILE_DISABLE=1 tar -cf - -C "$tmp" Dockerfile style.css | helpdesk_ssh -T "${opts[@]}" helpdesk "set -- '$tag'; $(cat docker-build.sh)"
)
build_toolbar
image=$(helpdesk_ssh "${opts[@]}" helpdesk "docker image inspect --format '{{.Id}}' $tag")
[[ $image =~ ^sha256:[0-9a-f]{64}$ ]]
stage="activating the toolbar update"
echo "Enter your sudo password when prompted."
payload=$(base64 < update-welcome.sh | tr -d '\n')
unit=webjects-toolbar-$(date +%s)
helpdesk_ssh -t "${opts[@]}" helpdesk "sudo systemd-run --wait --collect --unit=$unit /bin/bash -c 'set -o pipefail; echo $payload | base64 -d | /bin/bash -s -- $image toolbar'; rc=\$?; sudo journalctl --no-pager -u $unit -n 16; exit \$rc"
curl -fsS --max-time 10 https://helpdesk.socs.uoguelph.ca/ | grep -F '<template id="welcome">' >/dev/null
echo "Verified HTTPS. Reload Developer Mode to see the updated buttons."
